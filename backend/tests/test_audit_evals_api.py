"""Tests for the audit API endpoints."""

from __future__ import annotations

import uuid

from dpdp_shield.api.schemas import AuditEntryResponse
from dpdp_shield.domain.models import AuditEntry


def test_audit_entries_for_user(audit_log, api_key_id):
    """Audit log entries contain masked text only -- no raw PII."""
    entry = AuditEntry(
        api_key_id=uuid.UUID(api_key_id),
        user_id="user-a",
        purpose="kyc",
        consent_ref="consent-1",
        masked_text="<AADHAAR_1> verified",
        tokens_count=1,
        timestamp="2026-12-24T10:00:00+00:00",
        decision="allow",
        reason="",
    )
    audit_log.append(entry)

    entries = audit_log.entries_for_user("user-a")
    assert len(entries) == 1
    assert entries[0].user_id == "user-a"
    assert entries[0].purpose == "kyc"
    assert entries[0].consent_ref == "consent-1"
    assert entries[0].masked_text == "<AADHAAR_1> verified"
    assert entries[0].tokens_count == 1
    assert entries[0].decision == "allow"
    assert entries[0].reason == ""

    # Raw PII must never appear in masked text.
    assert "1234" not in entries[0].masked_text
    assert "5678" not in entries[0].masked_text


def test_audit_entries_user_isolation(audit_log, api_key_id):
    """User B cannot see User A's audit entries."""
    audit_log.append(
        AuditEntry(
            api_key_id=uuid.UUID(api_key_id),
            user_id="user-a",
            purpose="kyc",
            consent_ref="c-1",
            masked_text="<AADHAAR_1>",
            tokens_count=1,
            timestamp="2026-12-24T10:00:00+00:00",
            decision="allow",
            reason="",
        )
    )

    entries_b = audit_log.entries_for_user("user-b")
    assert entries_b == []


def test_audit_entry_response_schema():
    """AuditEntryResponse serializes correctly."""
    entry = AuditEntryResponse(
        userId="user-a",
        purpose="kyc",
        consentRef="consent-1",
        maskedText="<AADHAAR_1> verified",
        tokensCount=1,
        timestamp="2026-12-24T10:00:00+00:00",
        decision="allow",
        reason="",
    )
    assert entry.userId == "user-a"
    assert entry.decision == "allow"
