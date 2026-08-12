import json
import uuid
from collections.abc import Awaitable, Callable
from typing import cast

from redis.asyncio import Redis
from starlette.datastructures import Headers
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.logging import (
    correlation_id_context,
    is_safe_correlation_id,
    request_id_context,
)
from app.core.metrics import record_http_request

RequestHandler = Callable[[Request], Awaitable[Response]]


class RequestBodyTooLargeError(Exception):
    pass


class RequestIdContextMiddleware:
    """Select the request ID before any pure-ASGI request boundary can reject."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming_id = Headers(scope=scope).get("x-request-id", "")
        request_id = incoming_id if is_safe_correlation_id(incoming_id) else str(uuid.uuid4())
        request_token = request_id_context.set(request_id)
        correlation_token = correlation_id_context.set(request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        async def add_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                if not any(name.lower() == b"x-request-id" for name, _ in headers):
                    headers.append((b"x-request-id", request_id.encode("ascii")))
                    message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, add_request_id)
        finally:
            correlation_id_context.reset(correlation_token)
            request_id_context.reset(request_token)


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, maximum_bytes: int) -> None:
        self.app = app
        self.maximum_bytes = maximum_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        content_length = Headers(scope=scope).get("content-length")
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                await self._send_error(send, 400, "invalid_request", "Invalid request")
                return
            if declared_length < 0:
                await self._send_error(send, 400, "invalid_request", "Invalid request")
                return
            if declared_length > self.maximum_bytes:
                await self._send_error(
                    send,
                    413,
                    "request_too_large",
                    "Request body exceeds the size limit",
                )
                return

        received_bytes = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.maximum_bytes:
                    raise RequestBodyTooLargeError
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except RequestBodyTooLargeError:
            if response_started:
                raise
            await self._send_error(
                send,
                413,
                "request_too_large",
                "Request body exceeds the size limit",
            )

    @staticmethod
    async def _send_error(send: Send, status_code: int, code: str, message: str) -> None:
        request_id = request_id_context.get()
        payload = json.dumps(
            {"error": {"code": code, "message": message, "request_id": request_id}},
            separators=(",", ":"),
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(payload)).encode("ascii")),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": payload})


class RequestMetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestHandler) -> Response:
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            settings = cast(Settings, request.app.state.settings)
            if settings.metrics_enabled:
                route_object = request.scope.get("route")
                route = getattr(route_object, "path", "unmatched")
                await record_http_request(
                    cast(Redis, request.app.state.redis),
                    method=request.method,
                    route=route,
                    status_code=status_code,
                )


RequestIdMiddleware = RequestIdContextMiddleware
