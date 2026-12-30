"""Postgres API key store with hashed keys."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.api_key import ApiKey
from dpdp_shield.domain.ports import ApiKeyStore

API_KEY_PREFIX = "dpk_"


def hash_api_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest stored for an API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class PostgresApiKeyStore(ApiKeyStore):
    """Create and authenticate API keys; only hashes are stored."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_key(self, user_id: uuid.UUID, name: str) -> tuple[uuid.UUID, str]:
        """Create a key owned by ``user_id`` with ``name``, returning ``(api_key_id, raw_key)`` once.

        Only the SHA-256 hash of ``raw_key`` is persisted. ``name`` is a
        non-unique label; the UUID is the data scope.
        """
        if not user_id:
            raise ValueError("user_id is required")
        if not name or not name.strip():
            raise ValueError("name is required")

        raw_key = f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"
        api_key_id = uuid.uuid4()
        self._session.add(
            ApiKey(
                id=api_key_id,
                user_id=user_id,
                name=name.strip(),
                api_key_hash=hash_api_key(raw_key),
            )
        )
        self._session.commit()
        return api_key_id, raw_key

    def authenticate(self, raw_key: str) -> uuid.UUID | None:
        """Return the ``api_key_id`` for a valid active raw key, otherwise ``None``.

        Revoked keys are rejected.
        """
        if not raw_key or not raw_key.strip():
            return None
        row = self._session.scalar(
            select(ApiKey).where(
                ApiKey.api_key_hash == hash_api_key(raw_key),
                ApiKey.revoked_at.is_(None),
            )
        )
        if row is None:
            return None
        return row.id

    def get_user_id(self, api_key_id: uuid.UUID) -> uuid.UUID | None:
        """Return the ``user_id`` that owns ``api_key_id``, or ``None``."""
        row = self._session.scalar(select(ApiKey.user_id).where(ApiKey.id == api_key_id))
        return row

    def list_keys(self, user_id: uuid.UUID) -> list[dict]:
        """List all API keys for ``user_id`` (metadata only, no raw keys)."""
        rows = self._session.scalars(
            select(ApiKey).where(ApiKey.user_id == user_id).order_by(ApiKey.created_at.desc())
        ).all()
        return [
            {
                "apiKeyId": str(row.id),
                "name": row.name,
                "createdAt": row.created_at.isoformat(),
                "revokedAt": row.revoked_at.isoformat() if row.revoked_at else None,
            }
            for row in rows
        ]

    def revoke_key(self, api_key_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Revoke a specific API key if owned by ``user_id``."""
        row = self._session.scalar(
            select(ApiKey).where(ApiKey.id == api_key_id, ApiKey.user_id == user_id)
        )
        if row is None:
            raise ValueError("API key not found or not owned by this user")
        row.revoked_at = datetime.now(timezone.utc)
        self._session.commit()

    def revoke_keys_for_user(self, user_id: uuid.UUID) -> None:
        """Revoke all API keys owned by ``user_id``."""
        self._session.execute(
            update(ApiKey)
            .where(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
            .values(revoked_at=datetime.now(timezone.utc))
        )
        self._session.commit()
