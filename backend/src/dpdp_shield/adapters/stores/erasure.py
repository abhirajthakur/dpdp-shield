"""Postgres erasure store backed by the append-only audit trail.

Erasure never edits or deletes audit rows. It appends one ``erased`` marker
row; audit reads hide earlier rows for that owner and end user while keeping
the marker and later calls visible. Audit rows remain retained per DPDP Rule
8(3) for at least one year.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from dpdp_shield.adapters.stores.audit import latest_erasure_cutoffs
from dpdp_shield.adapters.stores.models.audit import AuditLog as AuditLogRow
from dpdp_shield.domain.models import ErasureReceipt, RetainedRecord
from dpdp_shield.domain.ports import ErasureStore

_RETENTION_WHY = (
    "DPDP Rule 8(3) - audit records retained in restricted storage for at least one year"
)


class PostgresErasureStore(ErasureStore):
    """Owner-scoped erasure implemented by appending to the audit trail."""

    def __init__(
        self,
        session: Session,
        owner_user_id: uuid.UUID,
        api_key_id: uuid.UUID,
        provider: str = "system",
        model: str = "erasure",
    ) -> None:
        if not owner_user_id:
            raise ValueError("owner_user_id is required")
        if not api_key_id:
            raise ValueError("api_key_id is required")
        self._session = session
        self._owner_user_id = owner_user_id
        self._api_key_id = api_key_id
        self._provider = provider
        self._model = model

    def erase(self, end_user_id: str) -> ErasureReceipt:
        now = datetime.now(timezone.utc)
        try:
            cutoffs = latest_erasure_cutoffs(self._session, self._owner_user_id)
            previous_cutoff = cutoffs.get(end_user_id)

            count_statement = (
                select(func.count())
                .select_from(AuditLogRow)
                .where(
                    AuditLogRow.owner_user_id == self._owner_user_id,
                    AuditLogRow.end_user_id == end_user_id,
                )
            )
            if previous_cutoff is not None:
                count_statement = count_statement.where(
                    AuditLogRow.id >= previous_cutoff
                )
            hidden_count = int(self._session.scalar(count_statement) or 0)

            self._session.add(
                AuditLogRow(
                    owner_user_id=self._owner_user_id,
                    api_key_id=self._api_key_id,
                    end_user_id=end_user_id,
                    purpose=None,
                    consent_ref=None,
                    provider=self._provider,
                    model=self._model,
                    pii_counts={},
                    status="erased",
                    reason_code="erasure",
                    timestamp=now,
                )
            )
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        total_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(AuditLogRow)
                .where(
                    AuditLogRow.owner_user_id == self._owner_user_id,
                    AuditLogRow.end_user_id == end_user_id,
                )
            )
            or 0
        )
        deleted = []
        if hidden_count:
            deleted.append(
                f"audit_log: {hidden_count} earlier row(s) hidden from GET /audit "
                f"for end user {end_user_id}"
            )
        retained = [
            RetainedRecord(
                what=f"audit_log: {total_count} retained row(s) for end user {end_user_id}",
                why=_RETENTION_WHY,
                until_when=_retention_until(now.date()),
            )
        ]
        return ErasureReceipt(deleted=deleted, retained=retained, failed=[])


def _retention_until(erased_on: date) -> str:
    """Return one calendar year after ``erased_on`` (at least a full year)."""
    try:
        return erased_on.replace(year=erased_on.year + 1).isoformat()
    except ValueError:
        # 29 February -> 28 February the following year.
        return erased_on.replace(year=erased_on.year + 1, day=28).isoformat()
