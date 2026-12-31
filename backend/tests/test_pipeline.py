"""Tests for the pipeline: validate, mask, LLM, restore and audit metadata."""

from __future__ import annotations

import uuid

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.domain.models import AuditEntry, PiiCount
from dpdp_shield.services.pipeline import run_pipeline


def test_pipeline_valid_request_records_counts(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="I can help with that.")
    detectors = [AadhaarDetector(), PANDetector(), PhoneDetector()]

    result = run_pipeline(
        text="bhai mera aadhar no 1234 5678 9012 hai",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="account_update",
        consent_ref="consent-123",
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "sent"
    assert result.decision == "allow"
    assert result.error is None
    assert result.restored_response == "I can help with that."
    assert result.timings.total_ms >= 0
    assert "1234 5678 9012" not in result.masked_text
    assert "<AADHAAR_1>" in result.masked_text
    assert len(llm.calls) == 1
    assert "1234 5678 9012" not in llm.calls[0]

    entry = result.audit_entry
    assert entry.status == "sent"
    assert entry.owner_user_id == uuid.UUID(user_id)
    assert entry.end_user_id == "user-a"
    assert entry.provider == "fake"
    assert entry.model == "fake"
    assert entry.pii_counts == (PiiCount(kind="aadhaar", count=1),)
    assert entry.reason_code == ""
    assert "1234" not in repr(entry)
    assert "aadhar" not in repr(entry)


def test_pipeline_missing_purpose_blocks_without_storing_context(
    audit_log, api_key_id, user_id
):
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
    assert result.masked_text == ""
    assert result.llm_response is None
    assert result.restored_response is None
    assert llm.calls == []

    entry = result.audit_entry
    assert entry.status == "blocked"
    assert entry.reason_code == "missing_purpose"
    assert entry.end_user_id is None
    assert entry.purpose is None
    assert entry.consent_ref is None
    assert entry.pii_counts == ()


def test_pipeline_missing_message_blocks_llm(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="should not be called")

    result = run_pipeline(
        text="   ",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="support",
        consent_ref="consent-1",
        detectors=[AadhaarDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "blocked"
    assert result.error_code == "missing_message"
    assert llm.calls == []
    assert result.audit_entry.status == "blocked"


def test_pipeline_pii_in_end_user_id_does_not_store_rejected_value(
    audit_log, api_key_id, user_id
):
    llm = FakeLLM(response="should not be called")
    raw_id = "user_aadhar_123456789012"

    result = run_pipeline(
        text="hello",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id=raw_id,
        purpose="support",
        consent_ref="consent-1",
        detectors=[AadhaarDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "blocked"
    assert result.error_code == "pii_in_end_user_id"
    assert result.audit_entry.end_user_id is None
    assert raw_id not in repr(result.audit_entry)
    assert llm.calls == []


def test_pipeline_cross_user_isolation(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="Token <AADHAAR_1> looks valid.")
    detectors = [AadhaarDetector()]

    result_a = run_pipeline(
        text="aadhar 1234 5678 9012",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="kyc",
        consent_ref="consent-a",
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
    )
    assert result_a.status == "sent"

    result_b = run_pipeline(
        text="check this token <AADHAAR_1>",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-b",
        purpose="kyc",
        consent_ref="consent-b",
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
    )
    assert result_b.status == "sent"
    assert "<AADHAAR_1>" in result_b.restored_response
    assert "1234 5678 9012" not in result_b.restored_response


def test_audit_rows_are_newest_first_and_filterable(audit_log, api_key_id, user_id):
    llm = FakeLLM(response="Done.")
    for user in ("user-x", "user-y"):
        run_pipeline(
            text="call me at 9876543210",
            api_key_id=uuid.UUID(api_key_id),
            owner_user_id=uuid.UUID(user_id),
            user_id=user,
            purpose="support",
            consent_ref=f"consent-{user}",
            detectors=[PhoneDetector()],
            llm=llm,
            audit_log=audit_log,
        )

    entries = audit_log.entries_for_key()
    assert [entry.end_user_id for entry in entries] == ["user-y", "user-x"]
    filtered = audit_log.entries_for_key("user-x")
    assert len(filtered) == 1
    assert filtered[0].pii_counts == (PiiCount(kind="phone", count=1),)
    assert filtered[0].status == "sent"


def test_pipeline_detector_error_is_failed_without_exception_text(
    audit_log, api_key_id, user_id
):
    class BadDetector:
        kind = "bad"

        def detect(self, text):
            raise RuntimeError("detector crashed with 1234 secret")

    llm = FakeLLM(response="x")
    result = run_pipeline(
        text="hello",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="chat",
        consent_ref="consent-1",
        detectors=[BadDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "failed"
    assert result.error_code == "detection_error"
    assert result.error == "Text processing failed"
    assert "detector crashed" not in result.error
    assert "secret" not in repr(result.audit_entry)
    assert llm.calls == []


def test_pipeline_llm_error_is_failed_with_counts(audit_log, api_key_id, user_id):
    class RaisingLLM(FakeLLM):
        def generate(self, prompt: str, **kwargs) -> str:
            self.calls.append(prompt)
            raise RuntimeError("provider leaked 1234 5678 9012")

    llm = RaisingLLM()
    result = run_pipeline(
        text="mera aadhar 1234 5678 9012 hai",
        api_key_id=uuid.UUID(api_key_id),
        owner_user_id=uuid.UUID(user_id),
        user_id="user-a",
        purpose="support",
        consent_ref="consent-1",
        detectors=[AadhaarDetector()],
        llm=llm,
        audit_log=audit_log,
    )

    assert result.status == "failed"
    assert result.error_code == "llm_error"
    assert result.audit_entry.pii_counts == (PiiCount(kind="aadhaar", count=1),)
    assert "1234 5678 9012" not in repr(result.audit_entry)
    assert "provider leaked" not in repr(result)


def test_audit_entry_fields():
    entry = AuditEntry(
        owner_user_id=uuid.uuid4(),
        api_key_id=uuid.uuid4(),
        end_user_id="user-42",
        purpose="kyc",
        consent_ref="c-99",
        provider="groq",
        model="openai/gpt-oss-20b",
        pii_counts=(PiiCount(kind="phone", count=1),),
        status="sent",
        timestamp="2026-12-24T10:00:00+00:00",
        reason_code="",
    )
    assert entry.owner_user_id
    assert entry.status == "sent"
    assert entry.pii_counts[0].count == 1
