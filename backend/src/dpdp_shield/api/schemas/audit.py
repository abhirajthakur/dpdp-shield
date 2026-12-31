"""Audit trail response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from dpdp_shield.api.schemas.base import BaseSchema


class AuditEntryResponse(BaseSchema):
    owner_user_id: uuid.UUID
    api_key_id: uuid.UUID
    end_user_id: str | None
    purpose: str | None
    consent_ref: str | None
    provider: str
    model: str
    pii_counts: dict[str, int]
    status: str
    reason_code: str | None
    timestamp: datetime
