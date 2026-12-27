"""Audit log port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import AuditEntry


class AuditLog(ABC):
    """Interface for the audit log.

    Only masked text is recorded -- never raw PII. Every entry carries a
    ``user_id``.
    """

    @abstractmethod
    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry."""
        raise NotImplementedError

    @abstractmethod
    def entries_for_user(self, user_id: str) -> list[AuditEntry]:
        """Return audit entries for ``user_id`` (masked text only)."""
        raise NotImplementedError
