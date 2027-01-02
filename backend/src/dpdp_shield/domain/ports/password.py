"""Password hasher port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class PasswordHasher(ABC):
    """Interface for hashing and verifying user passwords."""

    @abstractmethod
    def hash(self, password: str) -> str:
        """Return a password hash suitable for storage."""
        raise NotImplementedError

    @abstractmethod
    def verify(self, password: str, password_hash: str | None) -> bool:
        """Verify ``password`` against ``password_hash``.

        When ``password_hash`` is ``None``, implementations must still perform
        password-hashing work to reduce timing differences and return ``False``.
        """
        raise NotImplementedError
