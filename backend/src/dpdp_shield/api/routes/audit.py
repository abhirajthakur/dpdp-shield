"""Audit log routes: GET /audit.

Returns audit entries for a given user. Only masked text is ever exposed
-- raw PII never appears in the audit view.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from dpdp_shield.api.deps import get_api_key_id, get_audit_log_store
from dpdp_shield.api.schemas import AuditEntryResponse
from dpdp_shield.domain.ports import AuditLog

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditEntryResponse])
def get_audit(
    userId: Annotated[str, Query(alias="userId")],
    api_key_id: Annotated[uuid.UUID, Depends(get_api_key_id)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log_store)],
) -> list[AuditEntryResponse]:
    """Return audit entries for ``userId`` in the key's scope (masked text only)."""
    entries = audit_log.entries_for_user(userId)
    return [
        AuditEntryResponse(
            userId=e.user_id,
            purpose=e.purpose,
            consentRef=e.consent_ref,
            maskedText=e.masked_text,
            tokensCount=e.tokens_count,
            timestamp=e.timestamp,
            decision=e.decision,
            reason=e.reason,
        )
        for e in entries
    ]
