"""Erasure store port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import ErasureReceipt


class ErasureStore(ABC):
    """Interface for a user-data store that supports erasure.

    Every store holds data scoped by ``user_id`` and can delete or retain
    records for a given user.
    """

    @abstractmethod
    def list_users(self) -> list[str]:
        """Return all user IDs that have data in this store."""
        raise NotImplementedError

    @abstractmethod
    def get_user_data(self, user_id: str) -> list[dict]:
        """Return masked data for ``user_id`` (never raw PII)."""
        raise NotImplementedError

    @abstractmethod
    def erase(self, user_id: str) -> ErasureReceipt:
        """Erase ``user_id``'s data from this store.

        Returns a receipt describing what was deleted and what was retained.
        """
        raise NotImplementedError
