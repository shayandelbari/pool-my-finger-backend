"""One error body for every failed request.

The shape is `{"code", "detail", "data", "fields"}`. `code` is what the app branches on;
`detail` is an English sentence for a code the app does not know yet. See
docs/contract/api-contract.md.
"""

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.core.limits import REQUEST_BODY_MAX_BYTES

logger = logging.getLogger(__name__)

# Statuses the contract names. Anything else keeps a snake_case fallback from the reason
# phrase, so a future route is not forced to invent a handler before it has a code.
_CODES = {
    401: "unauthorized",
    404: "not_found",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    500: "server_error",
    503: "unavailable",
}

_LOC_PREFIXES = {"body", "query", "path"}


class FieldError(BaseModel):
    path: str
    message: str


class ErrorBody(BaseModel):
    code: str
    detail: str
    data: dict[str, Any] | None = None
    fields: list[FieldError] | None = None


class APIError(Exception):
    """A failed request with a contract code. Routes raise this instead of HTTPException."""

    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        *,
        data: dict[str, Any] | None = None,
        fields: list[FieldError] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.detail = detail
        self.data = data
        self.fields = fields
        self.headers = headers
        super().__init__(detail)


def error_response(
    status_code: int,
    code: str,
    detail: str,
    *,
    data: dict[str, Any] | None = None,
    fields: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorBody(code=code, detail=detail, data=data, fields=fields)
    return JSONResponse(
        status_code=status_code, content=body.model_dump(mode="json"), headers=headers
    )


def code_for_status(status_code: int) -> str:
    if status_code in _CODES:
        return _CODES[status_code]
    reason = HTTPException(status_code=status_code).detail
    # HTTPException's default detail is the reason phrase ("Not Found").
    if isinstance(reason, str):
        return reason.lower().replace(" ", "_").replace("-", "_")
    return "server_error"


def field_path(location: tuple[Any, ...]) -> str:
    """Turn FastAPI's error location into the contract's dotted path.

    `("query", "days")` becomes `days`. A nested body error keeps its indexes.
    """
    parts = [str(part) for part in location if part not in _LOC_PREFIXES]
    return ".".join(parts)


def register_error_handlers(app: FastAPI) -> None:
    app.middleware("http")(_limit_body_size)
    app.add_exception_handler(APIError, _api_error)
    app.add_exception_handler(HTTPException, _http_exception)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled)


async def _limit_body_size(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Refuse a body over REQUEST_BODY_MAX_BYTES from its Content-Length, before reading it."""
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > REQUEST_BODY_MAX_BYTES:
        return error_response(413, "payload_too_large", "That request is too large.")
    return await call_next(request)


def _api_error(_request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, APIError):
        error = exc
    else:
        error = APIError(500, "server_error", "Something went wrong.")
    return error_response(
        error.status_code,
        error.code,
        error.detail,
        data=error.data,
        fields=error.fields,
        headers=error.headers,
    )


def _http_exception(_request: Request, exc: Exception) -> JSONResponse:
    error = exc if isinstance(exc, HTTPException) else HTTPException(status_code=500)
    detail = error.detail if isinstance(error.detail, str) else "The request failed."
    headers = {key: value for key, value in (error.headers or {}).items()}
    return error_response(
        error.status_code, code_for_status(error.status_code), detail, headers=headers
    )


def _validation_error(_request: Request, exc: Exception) -> JSONResponse:
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    fields = [
        FieldError(path=field_path(tuple(error.get("loc", ()))), message=str(error.get("msg", "")))
        for error in errors
    ]
    return error_response(
        422,
        "validation_error",
        "The request doesn't match the expected shape.",
        fields=fields,
    )


def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=exc)
    return error_response(500, "server_error", "Something went wrong.")
