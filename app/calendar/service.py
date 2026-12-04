"""Calendar routes. The port is the only thing that talks to Google."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlmodel import Session

from app.calendar import store
from app.calendar.crypto import decrypt_token, encrypt_token
from app.calendar.events import SwimEvent, swim_event
from app.calendar.port import (
    CalendarPort,
    CalendarUnavailable,
    InvalidAuthCode,
    NeedsReconnect,
)
from app.calendar.wire import BusyOut, ConnectionOut
from app.core.config import Settings
from app.core.errors import APIError, FieldError
from app.core.limits import (
    CALENDAR_BUSY_MAX_DAYS,
    CALENDAR_RETRY_BATCH,
    CALENDAR_RETRY_MAX_MINUTES,
    CALENDAR_SYNC_MIN_SECONDS,
)
from app.core.tokens import AuthUser
from app.models._columns import utc_now
from app.models.user.calendar_connection import CalendarConnection, CalendarStatus
from app.models.user.calendar_outbox import CalendarAction, CalendarOutbox
from app.models.user.notification import Notification
from app.models.user.scheduled_swim import CalendarState, ScheduledSwim
from app.plans.rules import as_utc
from app.plans.wire import PlannedSwim

_APP_CREATED = "https://www.googleapis.com/auth/calendar.app.created"
_FREEBUSY = "https://www.googleapis.com/auth/calendar.freebusy"
_HELD = {CalendarState.REMOVED_BY_USER, CalendarState.MOVED_BY_USER}


def connect(
    session: Session, user: AuthUser, code: str, *, port: CalendarPort, key: str, now: datetime
) -> ConnectionOut:
    _require_key(key)
    try:
        account = port.exchange(code)
    except InvalidAuthCode as error:
        raise APIError(422, "invalid_auth_code", "Google refused that code.") from error
    except CalendarUnavailable as error:
        raise APIError(503, "unavailable", "Google Calendar didn't answer.") from error
    missing = [scope for scope in (_APP_CREATED, _FREEBUSY) if scope not in account.scopes]
    if missing:
        raise APIError(
            422,
            "missing_scopes",
            "Google Calendar needs both permissions.",
            data={"missing": missing},
        )
    row = store.get_connection(session, user.id)
    try:
        calendar_id = _calendar_to_use(row, account.subject, account.refresh_token, port)
    except NeedsReconnect as error:
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.") from error
    except CalendarUnavailable as error:
        raise APIError(503, "unavailable", "Google Calendar didn't answer.") from error
    if row is not None and row.google_subject != account.subject:
        # Another Google account: the old grant is no longer used.
        _revoke_quietly(port, _token(row, key))
    if row is not None and row.calendar_id != calendar_id:
        # A new calendar: nothing in the old one is ours to track any more.
        _forget_calendar(session, user.id, now)
    if row is None:
        row = CalendarConnection(
            profile_id=user.id,
            google_account_email=account.email,
            google_subject=account.subject,
            calendar_id=calendar_id,
            refresh_token_encrypted=encrypt_token(account.refresh_token, key),
            granted_scopes=account.scopes,
            connected_at=now,
        )
        session.add(row)
    else:
        row.google_account_email = account.email
        row.google_subject = account.subject
        row.refresh_token_encrypted = encrypt_token(account.refresh_token, key)
        row.granted_scopes = account.scopes
        if row.calendar_id != calendar_id:
            row.sync_token = None
        row.calendar_id = calendar_id
        row.status = CalendarStatus.ACTIVE
        row.connected_at = now
    for notice in store.open_calendar_notices(session, user.id):
        if notice.kind == "calendar_needs_reconnect":
            notice.resolved_at = now
    session.flush()
    for swim in store.future_swims(session, user.id, now):
        mirror(session, user, swim, "upsert", port=port, key=key, now=now)
    return _connection(row)


def read_connection(session: Session, user: AuthUser) -> ConnectionOut:
    row = store.get_connection(session, user.id)
    if row is None:
        raise APIError(404, "calendar_not_connected", "Google Calendar isn't connected.")
    return _connection(row)


def disconnect(
    session: Session,
    user: AuthUser,
    *,
    remove_calendar: bool,
    port: CalendarPort,
    key: str,
    now: datetime | None = None,
) -> None:
    row = store.get_connection(session, user.id)
    if row is None:
        return
    token = _token(row, key)
    if remove_calendar and token is not None:
        try:
            port.delete_calendar(token, row.calendar_id)
        except NeedsReconnect, CalendarUnavailable:
            pass
    _revoke_quietly(port, token)
    _forget_calendar(session, user.id, now or utc_now())
    session.delete(row)
    session.flush()


def busy(
    session: Session,
    user: AuthUser,
    *,
    start: datetime,
    end: datetime,
    port: CalendarPort,
    key: str,
) -> list[BusyOut]:
    if as_utc(end) - as_utc(start) > timedelta(days=CALENDAR_BUSY_MAX_DAYS):
        raise APIError(
            422,
            "validation_error",
            "Ask for at most 12 weeks.",
            fields=[FieldError(path="to", message="Ask for at most 12 weeks.")],
        )
    row = _active(session, user)
    token = _token(row, key)
    if token is None:
        _mark_reconnect(session, user, row, now=as_utc(start))
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.")
    try:
        spans = port.busy(token, start, end)
    except NeedsReconnect as error:
        _mark_reconnect(session, user, row, now=as_utc(start))
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.") from error
    except CalendarUnavailable as error:
        raise APIError(503, "calendar_unavailable", "Google Calendar didn't answer.") from error
    return [BusyOut(start=span.start, end=span.end) for span in spans]


def sync(session: Session, user: AuthUser, *, port: CalendarPort, key: str, now: datetime) -> None:
    row = _active(session, user)
    if row.last_synced_at is not None:
        elapsed = (as_utc(now) - as_utc(row.last_synced_at)).total_seconds()
        if elapsed < CALENDAR_SYNC_MIN_SECONDS:
            return
    token = _token(row, key)
    if token is None:
        _mark_reconnect(session, user, row, now=now)
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.")
    try:
        changes, sync_token = port.changes(token, row.calendar_id, row.sync_token)
    except NeedsReconnect as error:
        _mark_reconnect(session, user, row, now=now)
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.") from error
    except CalendarUnavailable as error:
        raise APIError(503, "unavailable", "Google Calendar didn't answer.") from error
    for change in changes:
        _apply(session, user, change, now)
    row.sync_token = sync_token
    row.last_synced_at = now
    session.flush()


def restore(
    session: Session, user: AuthUser, swim_id: UUID, *, port: CalendarPort, key: str, now: datetime
) -> PlannedSwim:
    swim = _owned(session, user, swim_id)
    _active(session, user)
    mirror(session, user, swim, "upsert", port=port, key=key, now=now, force=True)
    if swim.calendar_state == CalendarState.SYNCED:
        _resolve(session, swim.id, now)
    return _show(session, swim, now)


def dismiss(session: Session, user: AuthUser, swim_id: UUID, *, now: datetime) -> PlannedSwim:
    swim = _owned(session, user, swim_id)
    if swim.calendar_state == CalendarState.REMOVED_BY_USER:
        _resolve(session, swim.id, now)
    return _show(session, swim, now)


def mirror(
    session: Session,
    user: AuthUser,
    swim: ScheduledSwim,
    action: str,
    *,
    port: CalendarPort | None,
    key: str,
    now: datetime,
    force: bool = False,
) -> None:
    """Write one swim to Google. A failure is queued; the swim is already saved."""
    if port is None:
        return
    row = store.get_connection(session, user.id)
    if row is None or row.status != CalendarStatus.ACTIVE:
        return
    if not force and swim.calendar_state in _HELD and action == "upsert":
        return
    token = _token(row, key)
    event = _event(session, swim, now)
    if token is None:
        _queue(session, user, swim, event, action, now, "The refresh token could not be read.")
        return
    try:
        if action == "delete":
            port.delete_event(token, row.calendar_id, event.event_id)
        else:
            port.upsert(token, row.calendar_id, event)
    except NeedsReconnect:
        _mark_reconnect(session, user, row, now=now)
        return
    except CalendarUnavailable as error:
        _queue(session, user, swim, event, action, now, str(error) or "Google didn't answer.")
        return
    if action == "upsert":
        swim.google_event_id = event.event_id
        swim.calendar_state = CalendarState.SYNCED
    stale = store.outbox_for(session, swim.id)
    if stale is not None:
        session.delete(stale)  # this write replaces whatever was waiting
    session.flush()


def _apply(session: Session, user: AuthUser, change, now: datetime) -> None:
    swim = store.swim_by_event(session, user.id, change.event_id)
    if swim is None or as_utc(swim.starts_at) <= as_utc(now):
        return
    if change.deleted:
        if swim.calendar_state == CalendarState.REMOVED_BY_USER:
            return
        swim.calendar_state = CalendarState.REMOVED_BY_USER
        _notice(session, user, swim, "calendar_event_deleted", "Cancel the swim too?", None, now)
        return
    if change.starts_at is None or change.ends_at is None:
        return
    if as_utc(change.starts_at) == as_utc(swim.starts_at) and as_utc(change.ends_at) == as_utc(
        swim.ends_at
    ):
        return
    if swim.calendar_state == CalendarState.MOVED_BY_USER:
        return
    swim.calendar_state = CalendarState.MOVED_BY_USER
    _notice(
        session,
        user,
        swim,
        "calendar_event_moved",
        "This event was moved.",
        {
            "moved_to": {
                "starts_at": as_utc(change.starts_at).isoformat(),
                "ends_at": as_utc(change.ends_at).isoformat(),
            }
        },
        now,
    )


@dataclass
class RunReport:
    """What one background calendar run did, for the CLI and the logs."""

    written: int = 0
    failed: int = 0
    waiting: int = 0  # the connection needs reconnecting, or the key can't be read
    dropped: int = 0  # nothing left to write: the swim or the connection is gone

    def summary(self) -> dict[str, int]:
        return {
            "written": self.written,
            "failed": self.failed,
            "waiting": self.waiting,
            "dropped": self.dropped,
        }


def configured(settings: Settings) -> bool:
    """Whether this deployment can talk to Google at all (client and token key set)."""
    return bool(
        settings.google_oauth_client_id
        and settings.google_oauth_client_secret.get_secret_value()
        and settings.calendar_token_key.get_secret_value()
    )


def retry_outbox(
    session: Session,
    *,
    port: CalendarPort,
    key: str,
    now: datetime,
    limit: int = CALENDAR_RETRY_BATCH,
) -> RunReport:
    """Try the queued writes that are due again. Each failure waits longer, up to a cap."""
    report = RunReport()
    for job in store.due_outbox(session, now, limit):
        connection = store.get_connection(session, job.profile_id)
        if connection is None:
            session.delete(job)
            report.dropped += 1
            continue
        token = _token(connection, key)
        if connection.status != CalendarStatus.ACTIVE or token is None:
            report.waiting += 1
            continue
        swim = session.get(ScheduledSwim, job.swim_id)
        if job.action == CalendarAction.UPSERT and (swim is None or swim.calendar_state in _HELD):
            session.delete(job)
            report.dropped += 1
            continue
        try:
            if job.action == CalendarAction.DELETE:
                port.delete_event(token, connection.calendar_id, job.event_id)
            else:
                assert swim is not None
                event = _event(session, swim, now)
                port.upsert(token, connection.calendar_id, event)
                swim.google_event_id = event.event_id
                swim.calendar_state = CalendarState.SYNCED
        except NeedsReconnect:
            _mark_reconnect(session, AuthUser(id=job.profile_id), connection, now=now)
            report.waiting += 1
            continue
        except CalendarUnavailable as error:
            job.attempts += 1
            wait = min(2**job.attempts, CALENDAR_RETRY_MAX_MINUTES)
            job.next_attempt_at = now + timedelta(minutes=wait)
            job.last_error = str(error) or "Google didn't answer."
            report.failed += 1
            continue
        session.delete(job)
        report.written += 1
    session.flush()
    return report


def refresh_pools(
    session: Session,
    pool_ids: Collection[int],
    *,
    port: CalendarPort,
    key: str,
    now: datetime,
) -> RunReport:
    """Rewrite the events of future swims at pools an import just changed.

    The event's title follows the swim's schedule status, so a session the City cancelled
    gets its warning here, and loses it again when the City undoes the change.
    """
    report = RunReport()
    for swim in store.future_swims_at_pools(session, pool_ids, now):
        connection = store.get_connection(session, swim.profile_id)
        if connection is None or connection.status != CalendarStatus.ACTIVE:
            continue
        if swim.calendar_state in _HELD:
            report.waiting += 1
            continue
        mirror(session, AuthUser(id=swim.profile_id), swim, "upsert", port=port, key=key, now=now)
        if swim.calendar_state == CalendarState.SYNCED:
            report.written += 1
        else:
            report.failed += 1
    session.flush()
    return report


def sync_all(session: Session, *, port: CalendarPort, key: str, now: datetime) -> RunReport:
    """Read Google's changes for every active connection (deleted or moved events)."""
    report = RunReport()
    for connection in store.active_connections(session):
        try:
            sync(session, AuthUser(id=connection.profile_id), port=port, key=key, now=now)
        except APIError as error:
            if error.code == "calendar_needs_reconnect":
                report.waiting += 1
            else:
                report.failed += 1
            continue
        report.written += 1
    session.flush()
    return report


def _calendar_to_use(
    row: CalendarConnection | None, subject: str, refresh_token: str, port: CalendarPort
) -> str:
    """Keep the user's Pool My Finger calendar when they reconnect the same Google account.

    A new calendar only for another account, or when the user deleted the old one.
    """
    if row is not None and row.google_subject == subject:
        if port.calendar_exists(refresh_token, row.calendar_id):
            return row.calendar_id
    return port.create_calendar(refresh_token)


def _forget_calendar(session: Session, profile_id: UUID, now: datetime) -> None:
    """The user's swims are no longer in a calendar we track: reset them and their notices."""
    for swim in store.swims_in_calendar(session, profile_id):
        swim.calendar_state = CalendarState.NONE
        swim.google_event_id = None
    for job in store.outbox_of(session, profile_id):
        session.delete(job)
    for notice in store.open_calendar_notices(session, profile_id):
        notice.resolved_at = now
    session.flush()


def _revoke_quietly(port: CalendarPort, token: str | None) -> None:
    if token is None:
        return
    try:
        port.revoke(token)
    except NeedsReconnect, CalendarUnavailable:
        pass  # a token Google already dropped needs no revoking


def _address(pool) -> str | None:
    if pool is None:
        return None
    parts = [pool.street_address, pool.postal_code]
    return ", ".join(part for part in parts if part) or None


def _event(session: Session, swim: ScheduledSwim, now: datetime) -> SwimEvent:
    from app.plans.service import event_bounds

    shown = _show(session, swim, now)
    starts_at, ends_at = event_bounds(session, swim, now)
    return swim_event(
        swim.id,
        pool_name=shown.pool_name,
        state=shown.schedule_status.state.value,
        message=shown.schedule_status.message,
        location=_address(store.pool_of(session, swim)),
        starts_at=starts_at,
        ends_at=ends_at,
    )


def _queue(
    session: Session,
    user: AuthUser,
    swim: ScheduledSwim,
    event: SwimEvent,
    action: str,
    now: datetime,
    reason: str,
) -> None:
    swim.google_event_id = event.event_id
    swim.calendar_state = CalendarState.PENDING
    existing = store.outbox_for(session, swim.id)
    kind = CalendarAction.DELETE if action == "delete" else CalendarAction.UPSERT
    if existing is None:
        session.add(
            CalendarOutbox(
                id=uuid4(),
                profile_id=user.id,
                swim_id=swim.id,
                event_id=event.event_id,
                action=kind,
                next_attempt_at=now,
                last_error=reason,
            )
        )
    else:
        existing.action = kind
        existing.next_attempt_at = now
        existing.last_error = reason
    session.flush()


def _notice(
    session: Session,
    user: AuthUser,
    swim: ScheduledSwim,
    kind: str,
    message: str,
    data: dict | None,
    now: datetime,
) -> None:
    if store.open_notice(session, user.id, kind, swim.id) is not None:
        return
    session.add(
        Notification(
            id=uuid4(),
            profile_id=user.id,
            kind=kind,
            swim_id=swim.id,
            on_date=swim.on_date,
            message=message,
            data=data,
            created_at=now,
        )
    )


def _mark_reconnect(
    session: Session, user: AuthUser, row: CalendarConnection, *, now: datetime
) -> None:
    row.status = CalendarStatus.NEEDS_RECONNECT
    if store.open_notice(session, user.id, "calendar_needs_reconnect", None) is None:
        session.add(
            Notification(
                id=uuid4(),
                profile_id=user.id,
                kind="calendar_needs_reconnect",
                message="Reconnect Google Calendar.",
                created_at=now,
            )
        )
    session.flush()


def _resolve(session: Session, swim_id: UUID, now: datetime) -> None:
    for notice in store.open_swim_notices(session, swim_id):
        notice.resolved_at = now
    session.flush()


def _active(session: Session, user: AuthUser) -> CalendarConnection:
    row = store.get_connection(session, user.id)
    if row is None:
        raise APIError(409, "calendar_not_connected", "Google Calendar isn't connected.")
    if row.status == CalendarStatus.NEEDS_RECONNECT:
        raise APIError(409, "calendar_needs_reconnect", "Reconnect Google Calendar.")
    return row


def _owned(session: Session, user: AuthUser, swim_id: UUID) -> ScheduledSwim:
    swim = session.get(ScheduledSwim, swim_id)
    if swim is None or swim.profile_id != user.id:
        raise APIError(404, "not_found", "That swim wasn't found.")
    return swim


def _token(row: CalendarConnection, key: str) -> str | None:
    if not key:
        return None
    try:
        return decrypt_token(row.refresh_token_encrypted, key)
    except NeedsReconnect:
        return None


def _require_key(key: str) -> None:
    if not key:
        raise APIError(503, "unavailable", "Calendar isn't configured.")


def _show(session: Session, swim: ScheduledSwim, now: datetime) -> PlannedSwim:
    from app.plans.service import show_swim

    return show_swim(session, swim, now)


def _connection(row: CalendarConnection) -> ConnectionOut:
    return ConnectionOut(
        google_account_email=row.google_account_email,
        status=row.status,
        connected_at=row.connected_at,
        last_synced_at=row.last_synced_at,
    )
