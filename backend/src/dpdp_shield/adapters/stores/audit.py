"""Postgres audit trail store.

Only metadata and PII counts are recorded -- never message text or raw PII.
Every entry carries an owner, API key and end user reference.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.models.audit import AuditLog as AuditLogRow
from dpdp_shield.domain.models import AuditEntry, PiiCount
from dpdp_shield.domain.ports import AuditLog


class PostgresAuditLog(AuditLog):
    """Append-only Postgres audit trail scoped to one API key."""

    def __init__(
        self,
        session: Session,
        api_key_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> None:
        if not api_key_id:
            raise ValueError("api_key_id is required")
        if not owner_user_id:
            raise ValueError("owner_user_id is required")
        self._session = session
        self._api_key_id = api_key_id
        self._owner_user_id = owner_user_id

    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry (metadata and counts only)."""
        if entry.api_key_id != self._api_key_id:
            raise ValueError("audit entry api_key_id does not match this audit log")
        if entry.owner_user_id != self._owner_user_id:
            raise ValueError("audit entry owner_user_id does not match this audit log")
        self._session.add(
            AuditLogRow(
                owner_user_id=self._owner_user_id,
                api_key_id=self._api_key_id,
                end_user_id=entry.end_user_id,
                purpose=entry.purpose,
                consent_ref=entry.consent_ref,
                provider=entry.provider,
                model=entry.model,
                pii_counts={item.kind: item.count for item in entry.pii_counts},
                status=entry.status,
                reason_code=entry.reason_code,
                timestamp=entry.timestamp,
            )
        )
        self._session.commit()

    def entries_for_key(self, end_user_id: str | None = None) -> list[AuditEntry]:
        """Return entries for this API key, newest first."""
        statement = select(AuditLogRow).where(
            AuditLogRow.api_key_id == self._api_key_id,
            AuditLogRow.owner_user_id == self._owner_user_id,
        )
        if end_user_id is not None:
            statement = statement.where(AuditLogRow.end_user_id == end_user_id)
        statement = statement.order_by(
            AuditLogRow.timestamp.desc(),
            AuditLogRow.id.desc(),
        )
        rows = self._session.scalars(statement).all()
        return [
            AuditEntry(
                owner_user_id=row.owner_user_id,
                api_key_id=row.api_key_id,
                end_user_id=row.end_user_id,
                purpose=row.purpose,
                consent_ref=row.consent_ref,
                provider=row.provider,
                model=row.model,
                pii_counts=tuple(
                    PiiCount(kind=kind, count=int(count))
                    for kind, count in sorted(row.pii_counts.items())
                ),
                status=row.status,
                timestamp=row.timestamp,
                reason_code=row.reason_code,
            )
            for row in rows
        ]
