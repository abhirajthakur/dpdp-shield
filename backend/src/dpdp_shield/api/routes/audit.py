"""Audit trail routes: GET /audit.

Returns audit metadata and PII counts for the calling API key, newest first.
Message text and raw PII are never stored or exposed.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from dpdp_shield.api.deps import get_audit_log_store
from dpdp_shield.api.schemas import AuditEntryResponse
from dpdp_shield.domain.ports import AuditLog

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditEntryResponse])
def get_audit(
    audit_log: Annotated[AuditLog, Depends(get_audit_log_store)],
    end_user_id: Annotated[str | None, Query(alias="endUserId")] = None,
) -> list[AuditEntryResponse]:
    """Return audit entries for the API key, optionally filtered by end user."""
    entries = audit_log.entries_for_key(end_user_id)
    return [
        AuditEntryResponse(
            owner_user_id=e.owner_user_id,
            api_key_id=e.api_key_id,
            end_user_id=e.end_user_id,
            purpose=e.purpose,
            consent_ref=e.consent_ref,
            provider=e.provider,
            model=e.model,
            pii_counts={item.kind: item.count for item in e.pii_counts},
            status=e.status,
            reason_code=e.reason_code or None,
            timestamp=e.timestamp,
        )
        for e in entries
    ]
