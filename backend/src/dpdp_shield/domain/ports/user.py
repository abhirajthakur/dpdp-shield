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
    def get_user_by_session_token(self, session_token: str) -> uuid.UUID | None:
        """Return the ``user_id`` that owns ``session_token``, or ``None``."""
        raise NotImplementedError

    @abstractmethod
    def create_user(self, email: str, password_hash: str) -> User:
        """Create a new user with ``email`` and ``password_hash``."""
        raise NotImplementedError

    @abstractmethod
    def verify_password(self, email: str, password: str) -> uuid.UUID | None:
        """Verify email+password, return ``user_id`` or ``None``."""
        raise NotImplementedError
