"""Tests for the audit trail store and response schema."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from dpdp_shield.api.schemas import AuditEntryResponse
from dpdp_shield.domain.models import AuditEntry, PiiCount


def _entry(api_key_id: str, owner_id: str, end_user_id: str = "user-a") -> AuditEntry:
    return AuditEntry(
        owner_user_id=uuid.UUID(owner_id),
        api_key_id=uuid.UUID(api_key_id),
        end_user_id=end_user_id,
        purpose="kyc",
        consent_ref="consent-1",
        provider="groq",
        model="openai/gpt-oss-20b",
        pii_counts=(PiiCount(kind="aadhaar", count=1),),
        status="sent",
        timestamp=datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc),
        reason_code="",
    )


def test_audit_entries_for_key(audit_log, api_key_id, user_id):
    audit_log.append(_entry(api_key_id, user_id))

    entries = audit_log.entries_for_key("user-a")
    assert len(entries) == 1
    assert entries[0].end_user_id == "user-a"
    assert entries[0].purpose == "kyc"
    assert entries[0].consent_ref == "consent-1"
    assert entries[0].provider == "groq"
    assert entries[0].pii_counts == (PiiCount(kind="aadhaar", count=1),)
    assert entries[0].status == "sent"


def test_audit_entries_user_isolation(audit_log, api_key_id, user_id):
    audit_log.append(_entry(api_key_id, user_id, "user-a"))
    assert audit_log.entries_for_key("user-b") == []


def test_audit_entry_response_schema():
    entry = AuditEntryResponse(
        owner_user_id=uuid.uuid4(),
        api_key_id=uuid.uuid4(),
        end_user_id="user-a",
        purpose="kyc",
        consent_ref="consent-1",
        provider="groq",
        model="openai/gpt-oss-20b",
        pii_counts={"aadhaar": 1},
        status="sent",
        reason_code=None,
        timestamp=datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc),
    )
    dumped = entry.model_dump(by_alias=True)
    assert dumped["endUserId"] == "user-a"
    assert dumped["piiCounts"] == {"aadhaar": 1}
    assert dumped["status"] == "sent"
    assert "maskedText" not in dumped
