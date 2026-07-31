from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core.config import Settings
from app.dependencies.database import DBSessionDep, SettingsDep
from app.models.user import User, UserSession
from app.repositories.sessions import authenticate_session
from app.security.csrf import validate_unsafe_request
from app.security.sessions import hash_token, tokens_match


@dataclass(slots=True)
class CurrentAuth:
    user: User
    session: UserSession


async def get_optional_auth(
    request: Request,
    db: DBSessionDep,
    settings: SettingsDep,
) -> CurrentAuth | None:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    authenticated = await authenticate_session(
        db,
        token_hash=hash_token(raw_token),
        settings=settings,
    )
    if authenticated is None:
        return None
    await db.commit()
    return CurrentAuth(user=authenticated.user, session=authenticated.session)


OptionalAuthDep = Annotated[CurrentAuth | None, Depends(get_optional_auth)]


async def get_current_auth(auth: OptionalAuthDep) -> CurrentAuth:
    if auth is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return auth


CurrentAuthDep = Annotated[CurrentAuth, Depends(get_current_auth)]


def require_authenticated_csrf(
    request: Request,
    auth: CurrentAuth,
    settings: Settings,
) -> None:
    validate_unsafe_request(request, settings)
    raw_csrf = request.headers.get("x-csrf-token")
    if not raw_csrf or not tokens_match(raw_csrf, auth.session.csrf_token_hash):
        raise HTTPException(status_code=403, detail="CSRF validation failed")
