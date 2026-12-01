"""Return the first answer for an Idempotency-Key, and remember it."""

from collections.abc import Callable
from uuid import UUID, uuid4

from fastapi.responses import JSONResponse, Response
from sqlmodel import Session

from app.buddies import store
from app.core.errors import APIError, ErrorBody
from app.models.user.idempotency import IdempotencyKey

Action = Callable[[], tuple[int, object | None]]


def run(session: Session, profile_id: UUID, key: str | None, action: Action) -> Response:
    if key:
        prior = store.stored_answer(session, profile_id, key)
        if prior is not None:
            return _replay(prior)
    try:
        status, payload = action()
    except APIError as error:
        if key:
            _remember(session, profile_id, key, error)
            session.commit()
        raise
    body = _payload(payload)
    if key:
        session.add(
            IdempotencyKey(
                id=uuid4(),
                profile_id=profile_id,
                key=key,
                status_code=status,
                body=body,
            )
        )
    session.commit()
    if status == 204:
        return Response(status_code=204)
    return JSONResponse(status_code=status, content=body)


def _remember(session: Session, profile_id: UUID, key: str, error: APIError) -> None:
    body = ErrorBody(
        code=error.code, detail=error.detail, data=error.data, fields=error.fields
    ).model_dump(mode="json")
    session.add(
        IdempotencyKey(
            id=uuid4(),
            profile_id=profile_id,
            key=key,
            status_code=error.status_code,
            body=body,
            headers=error.headers,
        )
    )


def _replay(prior: IdempotencyKey) -> Response:
    if prior.status_code == 204:
        return Response(status_code=204, headers=prior.headers)
    return JSONResponse(status_code=prior.status_code, content=prior.body, headers=prior.headers)


def _payload(payload: object | None) -> object | None:
    if payload is None:
        return None
    if isinstance(payload, list):
        return [_dump(item) for item in payload]
    return _dump(payload)


def _dump(payload: object) -> dict[str, object] | None:
    dump = getattr(payload, "model_dump", None)
    if dump is None:
        return None
    body = dump(mode="json", by_alias=True)
    if isinstance(body, dict):
        return body
    return None
