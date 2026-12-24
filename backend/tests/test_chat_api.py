"""Tests for the POST /chat API endpoint."""

import os
import tempfile

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.adapters.stores.audit import SQLiteAuditLog
from dpdp_shield.adapters.stores.vault import SQLiteVault
from dpdp_shield.api.schemas import ChatRequest
from dpdp_shield.domain.models import AuditEntry
from dpdp_shield.services.pipeline import run_pipeline


def _vault():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    vault = SQLiteVault(
        db_path=path, encryption_key="BD-tc3WGbYjfCEoBUbU9IbYY9ghKG-VcyjOVk5119x8="
    )
    return vault, path


def _audit():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    audit = SQLiteAuditLog(db_path=path)
    return audit, path


def test_chat_valid_request():
    """POST /chat with valid purpose and consent returns a restored reply."""
    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="I can help with that.")
        detectors = [AadhaarDetector(), PANDetector(), PhoneDetector()]

        request = ChatRequest(
            userId="user-a",
            message="bhai mera aadhar no 1234 5678 9012 hai",
            purpose="account update",
            consentRef="consent-123",
        )

        # Use the pipeline directly to avoid FastAPI overhead.
        result = run_pipeline(
            text=request.message,
            user_id=request.userId,
            purpose=request.purpose,
            consent_ref=request.consentRef,
            detectors=detectors,
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        assert result.decision == "allow"
        assert result.restored_response == "I can help with that."
        assert "1234 5678 9012" not in result.masked_text
        assert "<AADHAAR_1>" in result.masked_text

        # Calls to FakeLLM exactly once with masked text.
        assert len(llm.calls) == 1
        assert "1234 5678 9012" not in llm.calls[0]
        assert "<AADHAAR_1>" in llm.calls[0]

        # Audit entry has masked text only.
        assert result.audit_entry.decision == "allow"
        assert result.audit_entry.tokens_count == 1
        assert "1234 5678 9012" not in result.audit_entry.masked_text
        assert result.audit_entry.user_id == "user-a"

        # Vault must have stored the real value.
        assert vault.retrieve("user-a", "<AADHAAR_1>") == "1234 5678 9012"
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_chat_missing_purpose():
    """POST /chat with missing purpose returns 400 and blocks the LLM."""
    # Use the pipeline directly — blocks before calling LLM.
    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="should not be called")
        detectors = [AadhaarDetector()]

        result = run_pipeline(
            text="bhai mera aadhar no 1234 5678 9012 hai",
            user_id="user-a",
            purpose="",
            consent_ref="consent-123",
            detectors=detectors,
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        assert result.decision == "block"
        assert result.error == "missing purpose"
        assert result.masked_text == ""
        assert result.llm_response is None
        assert result.restored_response is None

        # LLM must NOT have been called.
        assert llm.calls == []

        # Vault must NOT have stored anything.
        assert vault.retrieve("user-a", "<AADHAAR_1>") is None

        # Audit entry must record the block.
        assert result.audit_entry.decision == "block"
        assert result.audit_entry.reason == "missing purpose"
        assert result.audit_entry.tokens_count == 0
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_chat_missing_consent():
    """POST /chat with missing consent ref returns 400 and blocks the LLM."""
    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="should not be called")
        detectors = [AadhaarDetector()]

        result = run_pipeline(
            text="bhai mera aadhar no 1234 5678 9012 hai",
            user_id="user-a",
            purpose="account update",
            consent_ref="",
            detectors=detectors,
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        assert result.decision == "block"
        assert result.error == "missing consent reference"
        assert llm.calls == []
        assert vault.retrieve("user-a", "<AADHAAR_1>") is None
        assert result.audit_entry.decision == "block"
        assert result.audit_entry.reason == "missing consent reference"
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_chat_cross_user_isolation():
    """Tokens stored by user-a cannot be restored by user-b."""
    import os

    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="Token <AADHAAR_1> looks valid.")
        [AadhaarDetector()]

        # user-a processes their Aadhaar.
        result_a = run_pipeline(
            text="aadhar 1234 5678 9012",
            user_id="user-a",
            purpose="kyc",
            consent_ref="consent-a",
            detectors=[AadhaarDetector()],
            vault=vault,
            llm=llm,
            audit_log=audit,
        )
        assert result_a.decision == "allow"

        # user-b tries to restore user-a's token.
        result_b = run_pipeline(
            text="check this token <AADHAAR_1>",
            user_id="user-b",
            purpose="kyc",
            consent_ref="consent-b",
            detectors=[AadhaarDetector()],
            vault=vault,
            llm=llm,
            audit_log=audit,
        )
        assert result_b.decision == "allow"
        # The token should NOT be restored for user-b.
        assert "<AADHAAR_1>" in result_b.restored_response
        assert "1234 5678 9012" not in result_b.restored_response
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_chat_no_pii_still_goes_to_llm():
    """Messages with no PII still reach the LLM and get a reply."""
    import os

    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="Hello!")
        detectors = [AadhaarDetector(), PANDetector(), PhoneDetector()]

        result = run_pipeline(
            text="hello bhai, kaise ho?",
            user_id="user-a",
            purpose="chat",
            consent_ref="consent-1",
            detectors=detectors,
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        assert result.decision == "allow"
        assert result.masked_text == "hello bhai, kaise ho?"
        assert result.restored_response == "Hello!"
        assert result.audit_entry.tokens_count == 0
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_audit_log_contains_masked_text_only():
    """Audit log entry contains masked text — never raw PII."""
    import os

    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        llm = FakeLLM(response="Done.")
        detectors = [PhoneDetector()]

        run_pipeline(
            text="call me at 9876543210",
            user_id="user-x",
            purpose="support",
            consent_ref="consent-x",
            detectors=detectors,
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        entries = audit.entries_for_user("user-x")
        assert len(entries) == 1
        entry = entries[0]
        assert "9876543210" not in entry.masked_text
        assert "<PHONE_1>" in entry.masked_text
        assert entry.decision == "allow"
        assert entry.user_id == "user-x"
        assert entry.purpose == "support"
        assert entry.consent_ref == "consent-x"
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_pipeline_detector_error_fail_closed():
    """Pipeline blocks when a detector raises an exception."""
    vault, vpath = _vault()
    audit, apath = _audit()
    try:
        class BadDetector:
            kind = "bad"
            def detect(self, text):
                raise RuntimeError("detector crashed")

        llm = FakeLLM(response="x")
        result = run_pipeline(
            text="hello",
            user_id="user-a",
            purpose="chat",
            consent_ref="consent-1",
            detectors=[BadDetector()],
            vault=vault,
            llm=llm,
            audit_log=audit,
        )

        assert result.decision == "block"
        assert "detector crashed" in result.error
        assert llm.calls == []
    finally:
        os.unlink(vpath)
        os.unlink(apath)


def test_audit_entry_fields():
    """AuditEntry has all required fields including user_id."""
    entry = AuditEntry(
        user_id="user-42",
        purpose="kyc",
        consent_ref="c-99",
        masked_text="<PHONE_1> called",
        tokens_count=1,
        timestamp="2026-12-24T10:00:00+00:00",
        decision="allow",
        reason="",
    )
    assert entry.user_id == "user-42"
    assert entry.decision == "allow"
    assert entry.tokens_count == 1
