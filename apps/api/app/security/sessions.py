import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Response

from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class TokenPair:
    raw: str
    digest: str


def utc_now() -> datetime:
    return datetime.now(UTC)


def generate_token() -> TokenPair:
    raw = secrets.token_urlsafe(32)
    return TokenPair(raw=raw, digest=hash_token(raw))


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def tokens_match(raw: str, expected_digest: str) -> bool:
    return hmac.compare_digest(hash_token(raw), expected_digest)


def absolute_expiry(settings: Settings, *, now: datetime | None = None) -> datetime:
    return (now or utc_now()) + timedelta(seconds=settings.session_absolute_seconds)


def idle_expiry(settings: Settings, *, now: datetime | None = None) -> datetime:
    return (now or utc_now()) + timedelta(seconds=settings.session_idle_seconds)


def set_session_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_absolute_seconds,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def set_pre_session_cookie(response: Response, settings: Settings, raw_token: str) -> None:
    response.set_cookie(
        key=settings.pre_session_cookie_name,
        value=raw_token,
        max_age=settings.pre_session_seconds,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_pre_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.pre_session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )
