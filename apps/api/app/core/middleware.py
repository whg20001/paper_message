import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import request_id_context

RequestHandler = Callable[[Request], Awaitable[Response]]


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestHandler) -> Response:
        incoming_id = request.headers.get("x-request-id", "")
        request_id = incoming_id if _is_safe_request_id(incoming_id) else str(uuid.uuid4())
        token = request_id_context.set(request_id)
        request.state.request_id = request_id
        try:
            response = await call_next(request)
            response.headers["x-request-id"] = request_id
            return response
        finally:
            request_id_context.reset(token)


def _is_safe_request_id(value: str) -> bool:
    return (
        0 < len(value) <= 128
        and value.isascii()
        and all(character.isalnum() or character in "-_." for character in value)
    )
