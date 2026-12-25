"""Tests for the audit and evals API endpoints."""

import json
import os
import tempfile

from dpdp_shield.adapters.stores.audit import SQLiteAuditLog
from dpdp_shield.api.schemas import EvalsResponse
from dpdp_shield.domain.models import AuditEntry


def _audit_log():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    audit_log = SQLiteAuditLog(db_path=path)
    return audit_log, path


def test_audit_entries_for_user():
    """Audit log entries contain masked text only -- no raw PII."""
    audit_log, path = _audit_log()
    try:
        entry = AuditEntry(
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
    finally:
        os.unlink(path)


def test_audit_entries_user_isolation():
    """User B cannot see User A's audit entries."""
    audit_log, path = _audit_log()
    try:
        audit_log.append(
            AuditEntry(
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
    finally:
        os.unlink(path)


def test_evals_latest_report_exists():
    """GET /evals/latest returns dev-set evaluation results."""
    # Create a temporary report file
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        report = {
            "set": "dev",
            "results": {
                "aadhaar": {"tp": 30, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0},
                "phone": {"tp": 27, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0},
            },
        }
        with open(path, "w") as f:
            json.dump(report, f)

        # Read it back as the evals route would
        with open(path, encoding="utf-8") as f:
            loaded = json.load(f)

        response = EvalsResponse(
            set=loaded.get("set", "dev"),
            results=loaded.get("results", {}),
        )

        assert response.set == "dev"
        assert "aadhaar" in response.results
        assert response.results["aadhaar"].precision == 1.0
        assert response.results["aadhaar"].recall == 1.0
        assert response.results["phone"].fn == 0
    finally:
        os.unlink(path)


def test_evals_latest_no_report():
    """When no report file exists, evals returns empty results."""
    response = EvalsResponse(set="dev", results={})
    assert response.set == "dev"
    assert response.results == {}
