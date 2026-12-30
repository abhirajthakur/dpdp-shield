"""Dependency injection and API-key authentication for the API.

Routes depend on these providers; providers build adapters via the registry.
The database session is yielded by core.database ``get_db`` and shared by
all stores in one request.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from dpdp_shield.api.schemas import ErrorDetail, ErrorResponse
from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.core.database import get_db
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import (
    LLM,
    ApiKeyStore,
    AuditLog,
    Detector,
    UserStore,
)
from dpdp_shield.registry import (
    build_api_key_store,
    build_audit_log,
    build_detectors,
    build_llm,
    build_user_store,
)


def _error_response(code: str, message: str) -> dict:
    return ErrorResponse(
        error=ErrorDetail(code=code, message=message),
    ).model_dump(by_alias=True)


def get_detector_list(
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[Detector]:
    return build_detectors(settings)


def get_api_key_store(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> ApiKeyStore:
    return build_api_key_store(settings, session)


def get_user_store(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> UserStore:
    return build_user_store(settings, session)


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    key_store: Annotated[ApiKeyStore | None, Depends(get_api_key_store)] = None,
    user_store: Annotated[UserStore | None, Depends(get_user_store)] = None,
) -> User:
    """Authenticate via ``Authorization: Bearer <session_token>`` and return the user.

    Returns ``401`` for missing or invalid session token.
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "Authentication is required"),
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "Invalid Authorization header"),
            headers={"WWW-Authenticate": "Bearer"},
        )

    assert key_store is not None
    assert user_store is not None

    user_id = user_store.get_user_by_session_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "Invalid session token"),
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = user_store.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "User not found"),
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_api_key_id(
    key_store: Annotated[ApiKeyStore, Depends(get_api_key_store)],
    authorization: Annotated[str | None, Header()] = None,
) -> uuid.UUID:
    """Authenticate ``Authorization: Bearer <key>`` and return the ``api_key_id``.

    Returns ``401`` for missing, malformed, invalid, or revoked keys.
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "API key is required"),
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "Invalid Authorization header"),
            headers={"WWW-Authenticate": "Bearer"},
        )

    api_key_id = key_store.authenticate(token)
    if api_key_id is None:
        raise HTTPException(
            status_code=401,
            detail=_error_response("unauthorized", "Invalid API key"),
            headers={"WWW-Authenticate": "Bearer"},
        )
    return api_key_id


def get_audit_log_store(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    api_key_id: Annotated[uuid.UUID, Depends(get_api_key_id)],
) -> AuditLog:
    return build_audit_log(settings, session, api_key_id)


def get_llm_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLM:
    return build_llm(settings)
