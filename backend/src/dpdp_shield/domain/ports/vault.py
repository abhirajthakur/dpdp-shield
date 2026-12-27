"""Vault port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class Vault(ABC):
    """Interface for the encrypted PII vault.

    Real PII values are stored encrypted at rest, scoped by ``user_id``.
    Tokens are the only values that leave the vault.
    """

    @abstractmethod
    def store(self, user_id: str, kind: str, value: str) -> str:
        """Encrypt and store ``value`` for ``user_id``, returning a token string.

        The token (e.g. ``<AADHAAR_1>``) is the only value that may leave this
        module.
        """
        raise NotImplementedError

    @abstractmethod
    def retrieve(self, user_id: str, token: str) -> str | None:
        """Return the original value for ``token`` owned by ``user_id``.

        Returns ``None`` if the token is unknown or belongs to a different user.
        """
        raise NotImplementedError

    @abstractmethod
    def delete_user(self, user_id: str) -> int:
        """Delete all vault entries for ``user_id``.

        Returns the number of entries deleted.
        """
        raise NotImplementedError
