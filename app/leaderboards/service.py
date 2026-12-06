"""Weekly boards. Read-only: nothing is stored, every board is computed on request."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlmodel import Session

from app.core.config import get_settings
from app.core.errors import APIError
from app.core.limits import PUBLIC_BOARD_SIZE
from app.core.tokens import AuthUser
from app.goals.weeks import week_start
from app.leaderboards import store
from app.leaderboards.ranking import Ranked, Standing, ranked
from app.leaderboards.wire import Board, LeaderboardOut, LeaderboardRow
from app.models.user.profile import Profile


def read_board(session: Session, user: AuthUser, board: Board, *, now: datetime) -> LeaderboardOut:
    """This week's board, Monday 00:00 to Monday 00:00 Montréal time, for everyone."""
    profile = session.get(Profile, user.id)
    if profile is None:
        raise APIError(404, "profile_missing", "Finish setting up your profile.")
    zone = get_settings().catalog_timezone
    monday = week_start(now, zone)
    start, end = _week_bounds(monday, zone)

    if board is Board.BUDDIES:
        if not profile.on_leaderboards:
            raise APIError(409, "not_on_board", "Turn on the Swim Buddies leaderboard first.")
        ids = [profile.id, *store.accepted_buddy_ids(session, profile.id)]
        totals = store.week_totals(session, start, end, public=False, profile_ids=ids)
        rows = ranked(
            [
                Standing(person.id, person.display_name or person.username, meters, health)
                for person, meters, health in totals
            ]
        )
        return LeaderboardOut(
            board=board,
            week_start=monday,
            entries=[_row(row, profile.id) for row in rows],
            me=None,
        )

    if not profile.on_public_leaderboard:
        raise APIError(409, "not_on_board", "Turn on the public leaderboard first.")
    totals = store.week_totals(session, start, end, public=True)
    rows = ranked(
        [Standing(person.id, person.username, meters, health) for person, meters, health in totals]
    )
    top = rows[:PUBLIC_BOARD_SIZE]
    mine = next((row for row in rows if row.standing.profile_id == profile.id), None)
    in_top = mine is not None and any(row.standing.profile_id == profile.id for row in top)
    return LeaderboardOut(
        board=board,
        week_start=monday,
        entries=[_row(row, profile.id) for row in top],
        me=_row(mine, profile.id) if mine is not None and not in_top else None,
    )


def _week_bounds(monday: date, zone: str) -> tuple[datetime, datetime]:
    local = ZoneInfo(zone)
    start = datetime.combine(monday, time(0), tzinfo=local)
    end = datetime.combine(monday + timedelta(days=7), time(0), tzinfo=local)
    return start.astimezone(UTC), end.astimezone(UTC)


def _row(row: Ranked, viewer: UUID) -> LeaderboardRow:
    return LeaderboardRow(
        rank=row.rank,
        name=row.standing.name,
        distance_meters=row.standing.distance_meters,
        health_kit_meters=row.standing.health_kit_meters,
        is_me=row.standing.profile_id == viewer,
    )
