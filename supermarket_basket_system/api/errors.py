"""One error format for every failure, so a frontend needs a single handler:

    {"error": {"status": 404, "message": "No basket with transaction_id=9",
               "fields": [], "request_id": "3f2a..."}}

`fields` lists which inputs were wrong when validation fails (422), e.g.
[{"field": "query.limit", "message": "Input should be greater than or equal to 1"}].
A 500 never shows internals to the client; the traceback goes to the log under
the same request_id so the two can be matched.
"""

from __future__ import annotations

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("basket_api")
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def error_response(request: Request, status: int, message: str,
                   fields: list[dict[str, str]] | None = None) -> JSONResponse:
    body = {"error": {"status": status, "message": message, "fields": fields or [],
                      "request_id": _request_id(request)}}
    return JSONResponse(body, status_code=status, headers={"X-Request-ID": _request_id(request)})


def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    response = error_response(request, exc.status_code, str(exc.detail))
    for name, value in (exc.headers or {}).items():  # e.g. Allow on a 405
        response.headers[name] = value
    return response


def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = [{"field": ".".join(str(part) for part in e["loc"]), "message": e["msg"]} for e in exc.errors()]
    return error_response(request, 422, "The request has invalid or missing values", fields)


def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled error request_id=%s %s %s", _request_id(request), request.method,
              request.url.path, exc_info=exc)
    return error_response(request, 500, "Internal server error")


def install(app: FastAPI) -> None:
    """Register the handlers and the request-logging middleware."""
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)

    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(Exception, _unhandled_error)

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        # Reuse a caller's id if it is harmless; otherwise make one (stops log injection).
        supplied = request.headers.get("x-request-id", "")
        request.state.request_id = supplied if _SAFE_ID.match(supplied) else uuid.uuid4().hex[:12]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", request.state.request_id)
        # Path only: query strings can hold search text, so they are not logged.
        log.info("%s %s -> %s %.1f ms request_id=%s", request.method, request.url.path,
                 response.status_code, (time.perf_counter() - started) * 1000, request.state.request_id)
        return response
