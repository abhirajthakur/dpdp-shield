"""Postgres audit log store.

Only masked text is recorded -- never raw PII. Every entry carries an
``api_key_id`` and ``user_id``.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.audit import AuditLog as AuditLogRow
from dpdp_shield.domain.models import AuditEntry
from dpdp_shield.domain.ports import AuditLog


class PostgresAuditLog(AuditLog):
    """Postgres-backed audit log scoped to one API key."""

    def __init__(self, session: Session, api_key_id: uuid.UUID) -> None:
        if not api_key_id:
            raise ValueError("api_key_id is required")
        self._session = session
        self._api_key_id = api_key_id

    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry (masked text only -- never raw PII)."""
        if entry.api_key_id != self._api_key_id:
            raise ValueError("audit entry api_key_id does not match this audit log")
        self._session.add(
            AuditLogRow(
                api_key_id=self._api_key_id,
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
        """Return audit entries for ``user_id`` in this API key's scope (masked only)."""
        rows = self._session.scalars(
            select(AuditLogRow)
            .where(
                AuditLogRow.api_key_id == self._api_key_id,
                AuditLogRow.user_id == user_id,
            )
            .order_by(AuditLogRow.id)
        ).all()
        return [
            AuditEntry(
                api_key_id=row.api_key_id,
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
