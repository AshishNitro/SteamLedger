"""Checks and logs that apply to every request. The log never holds request or plant data."""

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings

log = logging.getLogger("columnwise.request")
UPLOAD_PATH = re.compile(r"/api/columns/[^/]+/files")
SMALL_BODY = 1024 * 1024
MULTIPART_OVERHEAD = 64 * 1024


def error_response(status: int, code: str, message: str, details: list[str] | None = None) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "details": details or []}, status)


class Guard:
    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex[:12]
        started = time.perf_counter()
        status = 0

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["Cache-Control"] = "no-store"  # keeps plant data out of browser and proxy caches
            await send(message)

        try:
            app = _refusal(scope) or self._app
            await app(scope, _limited(scope, receive), send_with_id)
        except Exception:
            log.exception("request_id=%s failed", request_id)
            if status:
                raise
            answer = error_response(500, "server_error", f"Something went wrong. Reference: {request_id}")
            await answer(scope, receive, send_with_id)
        finally:
            if scope["path"] != "/healthz":
                ms = (time.perf_counter() - started) * 1000
                method, path = scope["method"], scope["path"]
                log.info("request_id=%s %s %s %s %.0f ms", request_id, method, path, status, ms)


def _refusal(scope: Scope) -> JSONResponse | None:
    headers = Headers(scope=scope)
    origin = headers.get("origin")
    is_write = scope["method"] not in ("GET", "HEAD", "OPTIONS")
    if is_write and origin is not None and origin not in get_settings().origins:
        return error_response(403, "wrong_origin", "This request came from another website.")
    if int(headers.get("content-length", 0)) > _body_limit(scope):
        return error_response(413, "too_large", _too_large_message(scope))
    return None


def _is_upload(scope: Scope) -> bool:
    return scope["method"] == "POST" and UPLOAD_PATH.fullmatch(scope["path"]) is not None


def _body_limit(scope: Scope) -> int:
    if _is_upload(scope):
        return get_settings().max_upload_mb * 1024 * 1024 + MULTIPART_OVERHEAD
    return SMALL_BODY


def _too_large_message(scope: Scope) -> str:
    if _is_upload(scope):
        return f"This is too large. A file can have at most {get_settings().max_upload_mb} MB."
    return "This request is too large."


def _limited(scope: Scope, receive: Receive) -> Receive:
    """Count the body while it arrives, because Content-Length can be missing."""
    limit = _body_limit(scope)
    received = 0

    async def counted() -> Message:
        nonlocal received
        message = await receive()
        received += len(message.get("body", b""))
        if received > limit:
            raise HTTPException(413, _too_large_message(scope))
        return message

    return counted
