"""API key store port (interface)."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod


class ApiKeyStore(ABC):
    """Interface for creating and authenticating hashed API keys."""

    @abstractmethod
    def create_key(self, user_id: uuid.UUID, name: str) -> tuple[uuid.UUID, str]:
        """Create a key for ``user_id`` with ``name``, returning ``(api_key_id, raw_key)`` once.

        Only a hash of the raw key is persisted. ``name`` is a non-unique label;
        the ``api_key_id`` UUID is the data scope.
        """
        raise NotImplementedError

    @abstractmethod
    def authenticate(self, raw_key: str) -> uuid.UUID | None:
        """Return the ``api_key_id`` for a valid active raw key, otherwise ``None``.

        Revoked keys are rejected.
        """
        raise NotImplementedError

    @abstractmethod
    def get_user_id(self, api_key_id: uuid.UUID) -> uuid.UUID | None:
        """Return the ``user_id`` that owns ``api_key_id``, or ``None``."""
        raise NotImplementedError

    @abstractmethod
    def list_keys(self, user_id: uuid.UUID) -> list[dict]:
        """List all API keys for ``user_id`` (metadata only, no raw keys)."""
        raise NotImplementedError

    @abstractmethod
    def revoke_key(self, api_key_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Revoke a specific API key if owned by ``user_id``."""
        raise NotImplementedError
