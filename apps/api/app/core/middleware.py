import uuid
from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import Request, Response
from redis.asyncio import Redis
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import Settings
from app.core.logging import (
    correlation_id_context,
    is_safe_correlation_id,
    request_id_context,
)
from app.core.metrics import record_http_request

RequestHandler = Callable[[Request], Awaitable[Response]]


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestHandler) -> Response:
        incoming_id = request.headers.get("x-request-id", "")
        request_id = incoming_id if is_safe_correlation_id(incoming_id) else str(uuid.uuid4())
        request_token = request_id_context.set(request_id)
        correlation_token = correlation_id_context.set(request_id)
        request.state.request_id = request_id
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["x-request-id"] = request_id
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
            correlation_id_context.reset(correlation_token)
            request_id_context.reset(request_token)
