"""Erasure store port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import ErasureReceipt


class ErasureStore(ABC):
    """Interface for a store that can erase one end user's data."""

    @abstractmethod
    def erase(self, end_user_id: str) -> ErasureReceipt:
        """Erase or hide ``end_user_id``'s data from this store, scoped to its owner."""
        raise NotImplementedError
