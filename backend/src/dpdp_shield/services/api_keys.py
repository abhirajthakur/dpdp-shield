"""API key service: create, list, revoke API keys."""

from __future__ import annotations

import uuid

from dpdp_shield.api.schemas import ApiKeyInfo
from dpdp_shield.domain.ports import ApiKeyStore


def create_api_key(
    key_store: ApiKeyStore,
    user_id: uuid.UUID,
    name: str,
) -> tuple[uuid.UUID, str]:
    """Create an API key for ``user_id`` with ``name``.

    Returns ``(api_key_id, raw_key)``. The raw key is shown once.
    """
    if not user_id:
        raise ValueError("user_id is required")
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("name is required")
    return key_store.create_key(user_id, clean_name)


def list_api_keys(key_store: ApiKeyStore, user_id: uuid.UUID) -> list[ApiKeyInfo]:
    """List all API keys for ``user_id`` (metadata only, no raw keys)."""
    rows = key_store.list_keys(user_id)
    return [ApiKeyInfo(**row) for row in rows]


def revoke_api_key(
    key_store: ApiKeyStore,
    api_key_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Revoke an API key owned by ``user_id``."""
    key_store.revoke_key(api_key_id, user_id)
