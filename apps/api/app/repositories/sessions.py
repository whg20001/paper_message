import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User, UserSession
from app.security.sessions import absolute_expiry, generate_token, idle_expiry, utc_now


@dataclass(slots=True)
class CreatedSession:
    session: UserSession
    raw_session_token: str
    raw_csrf_token: str


@dataclass(slots=True)
class AuthenticatedSession:
    session: UserSession
    user: User


async def create_user_session(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    settings: Settings,
) -> CreatedSession:
    session_token = generate_token()
    csrf_token = generate_token()
    user_session = UserSession(
        user_id=user_id,
        token_hash=session_token.digest,
        csrf_token_hash=csrf_token.digest,
        expires_at=absolute_expiry(settings),
        idle_expires_at=idle_expiry(settings),
        last_seen_at=utc_now(),
    )
    db.add(user_session)
    await db.flush()
    return CreatedSession(
        session=user_session,
        raw_session_token=session_token.raw,
        raw_csrf_token=csrf_token.raw,
    )


async def authenticate_session(
    db: AsyncSession,
    *,
    token_hash: str,
    settings: Settings,
    touch: bool = True,
) -> AuthenticatedSession | None:
    now = utc_now()
    row = (
        await db.execute(
            select(UserSession, User)
            .join(User, User.id == UserSession.user_id)
            .where(
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                UserSession.idle_expires_at > now,
            )
        )
    ).one_or_none()
    if row is None:
        return None
    user_session, user = row
    if touch and user_session.last_seen_at <= now - timedelta(minutes=5):
        user_session.last_seen_at = now
        user_session.idle_expires_at = idle_expiry(settings, now=now)
        await db.flush()
    return AuthenticatedSession(session=user_session, user=user)


async def rotate_csrf(db: AsyncSession, user_session: UserSession) -> str:
    csrf_token = generate_token()
    user_session.csrf_token_hash = csrf_token.digest
    await db.flush()
    return csrf_token.raw


async def revoke_session(db: AsyncSession, session_id: uuid.UUID) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )


async def revoke_user_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utc_now())
    )
