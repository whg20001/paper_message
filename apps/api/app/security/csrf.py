import json
from dataclasses import dataclass

from fastapi import HTTPException, Request
from redis.asyncio import Redis

from app.core.config import Settings
from app.security.sessions import generate_token, hash_token, tokens_match


@dataclass(frozen=True, slots=True)
class PreSessionTokens:
    session_raw: str
    csrf_raw: str


def _pre_session_key(raw_session: str) -> str:
    return f"pre-session:{hash_token(raw_session)}"


async def create_pre_session(redis: Redis, settings: Settings) -> PreSessionTokens:
    session_token = generate_token()
    csrf_token = generate_token()
    value = json.dumps({"csrf_hash": csrf_token.digest}, separators=(",", ":"))
    await redis.set(_pre_session_key(session_token.raw), value, ex=settings.pre_session_seconds)
    return PreSessionTokens(session_raw=session_token.raw, csrf_raw=csrf_token.raw)


async def consume_pre_session(
    redis: Redis,
    settings: Settings,
    raw_session: str | None,
    raw_csrf: str | None,
) -> None:
    if not raw_session or not raw_csrf:
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    key = _pre_session_key(raw_session)
    value = await redis.get(key)
    if value is None:
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    try:
        csrf_hash = str(json.loads(value)["csrf_hash"])
    except (json.JSONDecodeError, KeyError, TypeError):
        await redis.delete(key)
        raise HTTPException(status_code=403, detail="CSRF validation failed") from None
    if not tokens_match(raw_csrf, csrf_hash):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
    await redis.delete(key)


def validate_unsafe_request(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origins:
        raise HTTPException(status_code=403, detail="Request origin is not allowed")
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site == "cross-site":
        raise HTTPException(status_code=403, detail="Cross-site request is not allowed")
