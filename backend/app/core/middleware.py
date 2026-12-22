from collections import defaultdict, deque
from threading import Lock
import time

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.dependencies import SESSION_COOKIE_NAME
from app.core.config import get_settings


class RequestSizeLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > self.max_bytes:
                    await self._reject(scope, receive, send, 413, "Request body is too large.")
                    return
            except ValueError:
                await self._reject(scope, receive, send, 400, "Invalid Content-Length header.")
                return

        received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _RequestTooLarge
            return message

        async def track_response(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, track_response)
        except _RequestTooLarge:
            if response_started:
                raise
            await self._reject(scope, receive, send, 413, "Request body is too large.")

    @staticmethod
    async def _reject(
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        message: str,
    ) -> None:
        await JSONResponse(
            status_code=status_code,
            content={"error": {"code": "request_rejected", "message": message}},
        )(scope, receive, send)


class _RequestTooLarge(Exception):
    pass


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def add_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                existing = {key.lower() for key, _value in headers}
                security_headers = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"strict-origin-when-cross-origin",
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                }
                if get_settings().is_production:
                    security_headers[b"strict-transport-security"] = (
                        b"max-age=31536000; includeSubDomains"
                    )
                headers.extend(
                    (key, value)
                    for key, value in security_headers.items()
                    if key not in existing
                )
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, add_headers)


class RequestSecurityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self._requests: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        method = scope.get("method", "GET").upper()
        settings = get_settings()
        origin = headers.get(b"origin")
        if method not in {"GET", "HEAD", "OPTIONS"} and origin is not None:
            supplied_origin = origin.decode("latin-1")
            if supplied_origin not in settings.cors_origins:
                await self._reject(scope, receive, send, 403, "Request origin is not permitted.")
                return
        if (
            method not in {"GET", "HEAD", "OPTIONS"}
            and SESSION_COOKIE_NAME.encode() in headers.get(b"cookie", b"")
            and origin is None
        ):
            await self._reject(scope, receive, send, 403, "Request origin is required.")
            return

        bucket = None
        limit = 60
        window_seconds = 60.0
        if scope.get("path") in {"/api/v1/auth/login", "/api/v1/auth/register"}:
            bucket = "auth"
            limit = settings.auth_login_requests_per_minute
        elif method not in {"GET", "HEAD", "OPTIONS"}:
            bucket = "write"
        if bucket is not None:
            client = scope.get("client")
            address = client[0] if client else "unknown"
            if not self._allow((address, bucket), limit, window_seconds):
                await self._reject(
                    scope,
                    receive,
                    send,
                    429,
                    "Too many requests. Please retry later.",
                    headers=[(b"retry-after", b"60")],
                )
                return
        await self.app(scope, receive, send)

    def _allow(self, key: tuple[str, str], limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            requests = self._requests[key]
            while requests and requests[0] <= cutoff:
                requests.popleft()
            if len(requests) >= limit:
                return False
            requests.append(now)
            if len(self._requests) > 2048:
                expired = [
                    item
                    for item, timestamps in self._requests.items()
                    if not timestamps or timestamps[-1] <= cutoff
                ]
                for item in expired:
                    self._requests.pop(item, None)
            return True

    @staticmethod
    async def _reject(
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        message: str,
        headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        await JSONResponse(
            status_code=status_code,
            headers={
                key.decode("latin-1"): value.decode("latin-1")
                for key, value in (headers or [])
            },
            content={"error": {"code": "request_rejected", "message": message}},
        )(scope, receive, send)
