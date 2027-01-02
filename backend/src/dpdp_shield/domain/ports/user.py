"""User store port (interface)."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from dpdp_shield.domain.models import User


class UserStore(ABC):
    """Interface for managing internal platform users."""

    @abstractmethod
    def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        """Return the user by id, or ``None`` if not found."""
        raise NotImplementedError

    @abstractmethod
    def get_user_by_email(self, email: str) -> User | None:
        """Return the user by email, or ``None`` if not found."""
        raise NotImplementedError

    @abstractmethod
    def get_password_hash(self, user_id: uuid.UUID) -> str | None:
        """Return the stored password hash for ``user_id``, or ``None``."""
        raise NotImplementedError

    @abstractmethod
    def create_user(self, email: str, password_hash: str | None) -> User:
        """Create a new user with ``email`` and optional ``password_hash``."""
        raise NotImplementedError
