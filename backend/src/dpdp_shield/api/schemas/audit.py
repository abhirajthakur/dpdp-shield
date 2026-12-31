"""Audit log response schemas."""

from __future__ import annotations

from dpdp_shield.api.schemas.base import BaseSchema


class AuditEntryResponse(BaseSchema):
    userId: str
    purpose: str
    consentRef: str
    maskedText: str
    tokensCount: int
    timestamp: str
    decision: str
    reason: str
