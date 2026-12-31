"""Tests for the demo /chat request shape through the shared pipeline."""

from __future__ import annotations

import uuid

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.api.schemas import ChatRequest
from dpdp_shield.domain.models import AuditEntry, PiiCount
from dpdp_shield.services.pipeline import run_pipeline


def test_chat_valid_request(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="I can help with that.")
    detectors = [AadhaarDetector(), PANDetector(), PhoneDetector()]
    request = ChatRequest(
        endUserId="user-a",
        message="bhai mera aadhar no 1234 5678 9012 hai",
        purpose="account_update",
        consentRef="consent-123",
    )

    result = run_pipeline(
        text=request.message,
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id=request.end_user_id,
        purpose=request.purpose,
        consent_ref=request.consent_ref,
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "sent"
    assert result.restored_response == "I can help with that."
    assert "1234 5678 9012" not in result.masked_text
    assert "<AADHAAR_1>" in result.masked_text
    assert len(llm.calls) == 1
    assert "1234 5678 9012" not in llm.calls[0]
    assert result.audit_entry.pii_counts == (PiiCount(kind="aadhaar", count=1),)
    assert result.audit_entry.end_user_id == "user-a"


def test_chat_missing_purpose_blocks(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="should not be called")
    result = run_pipeline(
        text="bhai mera aadhar no 1234 5678 9012 hai",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="",
        consent_ref="consent-123",
        detectors=[AadhaarDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "blocked"
    assert result.error == "missing purpose"
    assert llm.calls == []
    assert result.audit_entry.status == "blocked"
    assert result.audit_entry.end_user_id is None


def test_chat_missing_consent_blocks(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="should not be called")
    result = run_pipeline(
        text="mera aadhar 1234 5678 9012 hai",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="account_update",
        consent_ref="",
        detectors=[AadhaarDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "blocked"
    assert result.error == "missing consent reference"
    assert llm.calls == []
    assert result.audit_entry.reason_code == "missing_consent"


def test_chat_no_pii_still_goes_to_llm(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="Hello!")
    result = run_pipeline(
        text="hello bhai, kaise ho?",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="chat",
        consent_ref="consent-1",
        detectors=[AadhaarDetector(), PANDetector(), PhoneDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "sent"
    assert result.masked_text == "hello bhai, kaise ho?"
    assert result.audit_entry.pii_counts == ()
    assert result.audit_entry.status == "sent"


def test_audit_entry_fields():
    entry = AuditEntry(
        owner_user_id=uuid.uuid4(),
        api_key_id=uuid.uuid4(),
        end_user_id="user-42",
        purpose="kyc",
        consent_ref="c-99",
        provider="fake",
        model="fake",
        pii_counts=(PiiCount(kind="phone", count=1),),
        status="sent",
        timestamp="2026-12-24T10:00:00+00:00",
        reason_code="",
    )
    assert entry.end_user_id == "user-42"
    assert entry.status == "sent"
    assert entry.pii_counts[0].count == 1
