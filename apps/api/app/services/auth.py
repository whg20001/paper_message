from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.user import User
from app.repositories.sessions import CreatedSession, create_user_session
from app.repositories.users import create_user, get_user_by_email
from app.security.passwords import (
    PasswordRejectedError,
    hash_password_async,
    normalize_email,
    verify_password_async,
)


@dataclass(slots=True)
class LoginResult:
    user: User
    created_session: CreatedSession


async def register_account(db: AsyncSession, *, email: str, password: str) -> None:
    normalized_email = normalize_email(email)
    password_hash = await hash_password_async(password, email=normalized_email)
    existing = await get_user_by_email(db, normalized_email)
    if existing is not None:
        return
    try:
        await create_user(db, email=normalized_email, password_hash=password_hash)
        await db.commit()
    except IntegrityError:
        await db.rollback()


async def authenticate_account(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    settings: Settings,
) -> LoginResult | None:
    try:
        normalized_email = normalize_email(email)
    except ValueError:
        await verify_password_async(None, password)
        return None
    user = await get_user_by_email(db, normalized_email)
    password_hash = user.password_hash if user is not None else None
    if not await verify_password_async(password_hash, password):
        return None
    if user is None:
        return None
    created_session = await create_user_session(db, user_id=user.id, settings=settings)
    await db.commit()
    return LoginResult(user=user, created_session=created_session)


__all__ = ["PasswordRejectedError", "authenticate_account", "register_account"]
