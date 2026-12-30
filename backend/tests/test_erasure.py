"""Tests for erasure: user data deletion and receipt."""

from __future__ import annotations

from dpdp_shield.domain.models import ErasureReceipt, RetainedRecord
from dpdp_shield.domain.ports import ErasureStore
from dpdp_shield.services.erasure import erase_user


class _MemoryStore(ErasureStore):
    def __init__(self, user_id: str) -> None:
        self._user_id = user_id

    def list_users(self) -> list[str]:
        return [self._user_id]

    def get_user_data(self, user_id: str) -> list[dict]:
        if user_id != self._user_id:
            return []
        return [{"id": "memory:doc1", "masked_text": "<AADHAAR_1>"}]

    def erase(self, user_id: str) -> ErasureReceipt:
        if user_id != self._user_id:
            return ErasureReceipt(deleted=[], retained=[])
        self._user_id = ""
        return ErasureReceipt(deleted=["memory:doc1"], retained=[])


def test_erasure_service_aggregates_stores():
    vault = _MemoryStore("user-x")

    receipt = erase_user("user-x", [vault])

    assert vault.get_user_data("user-x") == []
    assert set(receipt.deleted) == {"memory:doc1"}


def test_erasure_store_port():
    """Verify ErasureStore port interface methods exist."""
    assert hasattr(ErasureStore, "list_users")
    assert hasattr(ErasureStore, "get_user_data")
    assert hasattr(ErasureStore, "erase")


def test_retained_record_model():
    record = RetainedRecord(
        what="audit log entry",
        why="DPDP Rule 8(3) - at least one year retention",
        until_when="2027-05-13",
    )
    assert record.what == "audit log entry"
    assert record.why == "DPDP Rule 8(3) - at least one year retention"
    assert record.until_when == "2027-05-13"


def test_erasure_receipt_model():
    receipt = ErasureReceipt(
        deleted=["memory:doc1"],
        retained=[
            RetainedRecord(
                what="audit log",
                why="DPDP Rule 8(3)",
                until_when="2027-05-13",
            )
        ],
    )
    assert len(receipt.deleted) == 1
    assert len(receipt.retained) == 1
    assert receipt.retained[0].why == "DPDP Rule 8(3)"
