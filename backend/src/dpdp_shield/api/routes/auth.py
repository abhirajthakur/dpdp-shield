"""Authentication routes: signup, login, logout, me.

Internal platform users own API keys. End customers (whose chats are
processed) are identified by ``endUserId`` in chat/audit requests and are
not stored by DPDP Shield.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from dpdp_shield.api.deps import (
    get_auth_rate_limiter,
    get_current_user,
    get_password_hasher,
    get_session_store,
    get_user_store,
    require_allowed_origin,
)
from dpdp_shield.api.schemas import (
    ErrorDetail,
    ErrorResponse,
    LoginRequest,
    LoginResponse,
    SignupRequest,
    SignupResponse,
    UserResponse,
)
from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import (
    PasswordHasher,
    RateLimiter,
    SessionStore,
    UserStore,
)
from dpdp_shield.services.session import issue_session, revoke_session
from dpdp_shield.services.user import authenticate_user, signup_user

router = APIRouter(prefix="/auth", tags=["auth"])


def _error_response(code: str, message: str) -> dict:
    return ErrorResponse(
        error=ErrorDetail(code=code, message=message),
    ).model_dump(by_alias=True)


def _client_key(request: Request, scope: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{scope}:{host}"


def _enforce_rate_limit(
    limiter: RateLimiter,
    settings: Settings,
    request: Request,
    scope: str,
    limit: int,
) -> None:
    allowed, retry_after = limiter.allow(
        _client_key(request, scope),
        limit=limit,
        window_seconds=settings.auth_rate_limit_window_seconds,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=_error_response("rate_limited", "Too many attempts. Try again later."),
            headers={"Retry-After": str(retry_after)},
        )


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    max_age = max(0, int(timedelta(hours=settings.session_max_lifetime_hours).total_seconds()))
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=max_age,
        path="/",
        secure=not settings.is_local_development(),
        httponly=True,
        samesite="lax",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=not settings.is_local_development(),
        httponly=True,
        samesite="lax",
    )


@router.post("/signup", response_model=SignupResponse, status_code=201)
def signup(
    request: Request,
    response: Response,
    body: SignupRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    user_store: Annotated[UserStore, Depends(get_user_store)],
    session_store: Annotated[SessionStore, Depends(get_session_store)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    limiter: Annotated[RateLimiter, Depends(get_auth_rate_limiter)],
) -> SignupResponse:
    """Create an internal user and start a session cookie."""
    _enforce_rate_limit(
        limiter,
        settings,
        request,
        "signup",
        settings.auth_signup_rate_limit,
    )
    try:
        user = signup_user(
            user_store,
            password_hasher,
            body.email,
            body.password,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=_error_response("signup_error", str(exc)),
        ) from exc

    token, _session = issue_session(
        session_store,
        user.id,
        timedelta(hours=settings.session_max_lifetime_hours),
    )
    _set_session_cookie(response, token, settings)
    return SignupResponse(userId=str(user.id), email=user.email)


@router.post("/login", response_model=LoginResponse)
def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    user_store: Annotated[UserStore, Depends(get_user_store)],
    session_store: Annotated[SessionStore, Depends(get_session_store)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    limiter: Annotated[RateLimiter, Depends(get_auth_rate_limiter)],
) -> LoginResponse:
    """Verify email and password and start a session cookie."""
    _enforce_rate_limit(
        limiter,
        settings,
        request,
        "login",
        settings.auth_login_rate_limit,
    )
    user = authenticate_user(
        user_store,
        password_hasher,
        body.email,
        body.password,
    )
    if user is None:
        raise HTTPException(
            status_code=401,
            detail=_error_response("invalid_credentials", "Invalid email or password"),
        )

    token, _session = issue_session(
        session_store,
        user.id,
        timedelta(hours=settings.session_max_lifetime_hours),
    )
    _set_session_cookie(response, token, settings)
    return LoginResponse(userId=str(user.id), email=user.email)


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    session_store: Annotated[SessionStore, Depends(get_session_store)],
    _origin: Annotated[None, Depends(require_allowed_origin)],
) -> Response:
    """End the current session immediately and clear the cookie."""
    token = request.cookies.get(settings.session_cookie_name)
    revoke_session(session_store, token)
    response = Response(status_code=204)
    _clear_session_cookie(response, settings)
    return response


@router.get("/me", response_model=UserResponse)
def me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return the current user for a valid session cookie."""
    return UserResponse(userId=str(current_user.id), email=current_user.email)
