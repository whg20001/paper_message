import hashlib

from fastapi import APIRouter, HTTPException, Request, Response, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.dependencies.auth import (
    CurrentAuthDep,
    OptionalAuthDep,
    require_authenticated_csrf,
)
from app.dependencies.database import DBSessionDep, RedisDep, SettingsDep
from app.repositories.sessions import revoke_session, rotate_csrf
from app.schemas.auth import (
    CsrfResponse,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    RegisterResponse,
    UserPublic,
)
from app.security.csrf import consume_pre_session, create_pre_session, validate_unsafe_request
from app.security.passwords import PasswordRejectedError, normalize_email
from app.security.rate_limit import enforce_rate_limit, opaque_rate_key
from app.security.sessions import (
    clear_pre_session_cookie,
    clear_session_cookie,
    set_pre_session_cookie,
    set_session_cookie,
)
from app.services.audit import record_audit_event
from app.services.auth import authenticate_account, register_account
from app.services.client_identity import audit_ip_hash

router = APIRouter(prefix="/auth", tags=["auth"])
_GENERIC_REGISTRATION = "If the address is eligible, the account is ready. Please sign in."
_GENERIC_LOGIN_FAILURE = "Email or password is incorrect"


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.partition(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def _limit(redis: Redis, *, key: str, limit: int, window: int) -> None:
    try:
        await enforce_rate_limit(redis, key=key, limit=limit, window_seconds=window)
    except RedisError as exc:
        raise HTTPException(
            status_code=503, detail="Authentication temporarily unavailable"
        ) from exc


@router.get("/csrf", response_model=CsrfResponse)
async def issue_csrf(
    request: Request,
    response: Response,
    auth: OptionalAuthDep,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> CsrfResponse:
    await _limit(
        redis,
        key=opaque_rate_key("csrf-ip", _client_key(request)),
        limit=60,
        window=60,
    )
    response.headers["Cache-Control"] = "no-store"
    if auth is not None:
        raw_csrf = await rotate_csrf(db, auth.session)
        await db.commit()
        return CsrfResponse(csrf_token=raw_csrf)
    tokens = await create_pre_session(redis, settings)
    set_pre_session_cookie(response, settings, tokens.session_raw)
    return CsrfResponse(csrf_token=tokens.csrf_raw)


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> RegisterResponse:
    validate_unsafe_request(request, settings)
    await consume_pre_session(
        redis,
        settings,
        request.cookies.get(settings.pre_session_cookie_name),
        request.headers.get("x-csrf-token"),
    )
    await _limit(
        redis,
        key=opaque_rate_key("register-ip", _client_key(request)),
        limit=5,
        window=3600,
    )
    clear_pre_session_cookie(response, settings)
    try:
        await register_account(db, email=payload.email, password=payload.password)
    except (PasswordRejectedError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return RegisterResponse(message=_GENERIC_REGISTRATION)


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: DBSessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> LoginResponse:
    validate_unsafe_request(request, settings)
    await consume_pre_session(
        redis,
        settings,
        request.cookies.get(settings.pre_session_cookie_name),
        request.headers.get("x-csrf-token"),
    )
    try:
        normalized_email = normalize_email(payload.email)
    except ValueError:
        normalized_email = hashlib.sha256(payload.email.encode("utf-8")).hexdigest()
    await _limit(
        redis,
        key=opaque_rate_key("login-account", normalized_email),
        limit=5,
        window=300,
    )
    await _limit(
        redis,
        key=opaque_rate_key("login-ip", _client_key(request)),
        limit=20,
        window=300,
    )
    clear_pre_session_cookie(response, settings)
    result = await authenticate_account(
        db,
        email=payload.email,
        password=payload.password,
        settings=settings,
    )
    if result is None:
        await record_audit_event(
            db,
            event_type="auth.login",
            outcome="failure",
            actor_role=None,
            ip_hash=audit_ip_hash(request, settings),
            safe_details={
                "reason_code": "invalid_credentials",
                "result_status": "login_failed",
            },
        )
        await db.commit()
        raise HTTPException(status_code=401, detail=_GENERIC_LOGIN_FAILURE)
    await record_audit_event(
        db,
        event_type="auth.login",
        outcome="success",
        actor_user_id=result.user.id,
        actor_role=result.user.role,
        target_type="user_session",
        target_id=str(result.created_session.session.id),
        ip_hash=audit_ip_hash(request, settings),
        safe_details={"result_status": "login_succeeded"},
    )
    await db.commit()
    set_session_cookie(response, settings, result.created_session.raw_session_token)
    return LoginResponse(
        user=UserPublic.model_validate(result.user),
        csrf_token=result.created_session.raw_csrf_token,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    auth: CurrentAuthDep,
    db: DBSessionDep,
    settings: SettingsDep,
) -> Response:
    require_authenticated_csrf(request, auth, settings)
    await revoke_session(db, auth.session.id)
    await record_audit_event(
        db,
        event_type="auth.logout",
        outcome="success",
        actor_user_id=auth.user.id,
        actor_role=auth.user.role,
        target_type="user_session",
        target_id=str(auth.session.id),
        ip_hash=audit_ip_hash(request, settings),
        safe_details={"result_status": "logout_succeeded"},
    )
    await db.commit()
    clear_session_cookie(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserPublic)
async def me(auth: CurrentAuthDep) -> UserPublic:
    return UserPublic.model_validate(auth.user)
