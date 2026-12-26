"""Audit log routes: GET /audit.

Returns audit entries for a given user. Only masked text is ever exposed
-- raw PII never appears in the audit view.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from dpdp_shield.api.schemas import AuditEntryResponse
from dpdp_shield.core.config import settings
from dpdp_shield.registry import build_audit_log

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=list[AuditEntryResponse])
def get_audit(userId: str = Query(..., alias="userId")) -> list[AuditEntryResponse]:
    """Return audit entries for ``userId`` (masked text only)."""
    audit_log = build_audit_log(settings)
    entries = audit_log.entries_for_user(userId)
    return [AuditEntryResponse.model_validate(e) for e in entries]
