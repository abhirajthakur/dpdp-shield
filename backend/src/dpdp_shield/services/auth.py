"""API key service: validation around the API key store port."""

from __future__ import annotations

import uuid

from dpdp_shield.domain.ports import ApiKeyStore


def create_api_key(key_store: ApiKeyStore, user_id: uuid.UUID, name: str) -> tuple[uuid.UUID, str]:
    """Validate inputs and create a hashed API key, returning ``(api_key_id, raw_key)``."""
    if not user_id:
        raise ValueError("user_id is required")
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("name is required")
    return key_store.create_key(user_id, clean_name)
