"""Audit log port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import AuditEntry


class AuditLog(ABC):
    """Append-only interface for the audit trail.

    Rows contain metadata and PII counts -- never message text or raw PII.
    Every entry carries an owner, API key and end user identifier.
    """

    @abstractmethod
    def append(self, entry: AuditEntry) -> None:
        """Append one immutable audit entry."""
        raise NotImplementedError

    @abstractmethod
    def entries_for_key(self, end_user_id: str | None = None) -> list[AuditEntry]:
        """Return entries for this API key, newest first.

        When ``end_user_id`` is given, only rows for that end user are
        returned.
        """
        raise NotImplementedError
