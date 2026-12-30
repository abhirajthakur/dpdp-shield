"""User routes: signup, signin, me.

Internal platform users own API keys. End customers (whose chats are
processed) are identified by ``userId`` in chat/audit requests and are
not stored by DPDP Shield.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from dpdp_shield.api.deps import (
    get_api_key_store,
    get_current_user_from_credentials,
    get_user_store,
)
from dpdp_shield.api.schemas import (
    ErrorDetail,
    ErrorResponse,
    SigninRequest,
    SigninResponse,
    SignupRequest,
    SignupResponse,
    UserResponse,
)
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import ApiKeyStore, UserStore
from dpdp_shield.services.user import signin_user, signup_user

router = APIRouter(tags=["users"])


@router.post("/users/signup", response_model=SignupResponse, status_code=201)
def signup(
    request: SignupRequest,
    key_store: Annotated[ApiKeyStore, Depends(get_api_key_store)],
    user_store: Annotated[UserStore, Depends(get_user_store)],
) -> SignupResponse:
    """Create a new internal platform user with email+password.

    Returns the user's id and email. A default API key is created for the user.
    """
    try:
        user_id = signup_user(key_store, user_store, request.email, request.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="signup_error", message=str(exc)),
            ).model_dump(by_alias=True),
        ) from exc
    return SignupResponse(userId=str(user_id), email=request.email.lower().strip())


@router.post("/users/signin", response_model=SigninResponse)
def signin(
    request: SigninRequest,
    user_store: Annotated[UserStore, Depends(get_user_store)],
) -> SigninResponse:
    """Look up user by email and verify password.

    Returns the user's id and email.
    """
    try:
        user_id = signin_user(user_store, request.email, request.password)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="signin_error", message=str(exc)),
            ).model_dump(by_alias=True),
        ) from exc
    return SigninResponse(userId=str(user_id), email=request.email.lower().strip())


@router.get("/users/me", response_model=UserResponse)
def get_me(
    current_user: Annotated[User, Depends(get_current_user_from_credentials)],
) -> UserResponse:
    """Return the current user's info."""
    return UserResponse(userId=str(current_user.id), email=current_user.email)
