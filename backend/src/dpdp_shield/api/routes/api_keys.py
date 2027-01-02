"""API key routes: create, list, revoke API keys.

Authenticated by the session cookie. Mutating routes check Origin.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from dpdp_shield.api.deps import (
    get_api_key_store,
    get_current_user,
    require_allowed_origin,
)
from dpdp_shield.api.schemas import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyListResponse,
    ErrorDetail,
    ErrorResponse,
)
from dpdp_shield.domain.models import User
from dpdp_shield.domain.ports import ApiKeyStore
from dpdp_shield.services.api_keys import create_api_key, list_api_keys, revoke_api_key

router = APIRouter(tags=["api-keys"])


@router.post("/api-keys", response_model=ApiKeyCreateResponse, status_code=201)
def create_key(
    request: ApiKeyCreateRequest,
    _user: Annotated[User, Depends(get_current_user)],
    _origin: Annotated[None, Depends(require_allowed_origin)],
    key_store: Annotated[ApiKeyStore, Depends(get_api_key_store)],
) -> ApiKeyCreateResponse:
    """Create a new API key for the authenticated user.

    The raw API key is returned once and only its hash is stored.
    """
    try:
        api_key_id, raw_key = create_api_key(key_store, _user.id, request.name)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="api_key_error", message=str(exc)),
            ).model_dump(by_alias=True),
        ) from exc
    return ApiKeyCreateResponse(
        apiKeyId=str(api_key_id),
        apiKey=raw_key,
    )


@router.get("/api-keys", response_model=ApiKeyListResponse)
def list_keys(
    _user: Annotated[User, Depends(get_current_user)],
    key_store: Annotated[ApiKeyStore, Depends(get_api_key_store)],
) -> ApiKeyListResponse:
    """List all API keys for the authenticated user (metadata only, no raw keys)."""
    keys = list_api_keys(key_store, _user.id)
    return ApiKeyListResponse(keys=keys)


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke_key(
    key_id: str,
    _user: Annotated[User, Depends(get_current_user)],
    _origin: Annotated[None, Depends(require_allowed_origin)],
    key_store: Annotated[ApiKeyStore, Depends(get_api_key_store)],
) -> None:
    """Revoke an API key owned by the authenticated user."""
    try:
        revoke_api_key(key_store, uuid.UUID(key_id), _user.id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="api_key_error", message=str(exc)),
            ).model_dump(by_alias=True),
        ) from exc
