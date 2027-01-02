"""Session store port (interface)."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from dpdp_shield.domain.models import UserSession


class SessionStore(ABC):
    """Interface for persistent server-side user sessions."""

    @abstractmethod
    def create_session(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        created_at: datetime,
        last_seen_at: datetime,
        expires_at: datetime,
    ) -> UserSession:
        """Create and store a session for ``user_id``."""
        raise NotImplementedError

    @abstractmethod
    def get_session_by_token_hash(self, token_hash: str) -> UserSession | None:
        """Return the session matching ``token_hash``, or ``None``."""
        raise NotImplementedError

    @abstractmethod
    def touch_session(self, session_id: uuid.UUID, last_seen_at: datetime) -> None:
        """Update ``last_seen_at`` for an existing session."""
        raise NotImplementedError

    @abstractmethod
    def delete_session(self, session_id: uuid.UUID) -> None:
        """Remove a session immediately."""
        raise NotImplementedError
