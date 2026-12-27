"""Postgres audit log store.

Only masked text is recorded -- never raw PII. Every entry carries a
``user_id``.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.audit import AuditLogEntry
from dpdp_shield.domain.models import AuditEntry
from dpdp_shield.domain.ports import AuditLog


class PostgresAuditLog(AuditLog):
    """Postgres-backed audit log."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry (masked text only -- never raw PII)."""
        self._session.add(
            AuditLogEntry(
                user_id=entry.user_id,
                purpose=entry.purpose,
                consent_ref=entry.consent_ref,
                masked_text=entry.masked_text,
                tokens_count=entry.tokens_count,
                timestamp=entry.timestamp,
                decision=entry.decision,
                reason=entry.reason,
            )
        )
        self._session.commit()

    def entries_for_user(self, user_id: str) -> list[AuditEntry]:
        """Return audit entries for ``user_id`` (masked text only)."""
        rows = self._session.scalars(
            select(AuditLogEntry)
            .where(AuditLogEntry.user_id == user_id)
            .order_by(AuditLogEntry.id)
        ).all()
        return [
            AuditEntry(
                user_id=row.user_id,
                purpose=row.purpose,
                consent_ref=row.consent_ref,
                masked_text=row.masked_text,
                tokens_count=row.tokens_count,
                timestamp=row.timestamp,
                decision=row.decision,
                reason=row.reason,
            )
            for row in rows
        ]
