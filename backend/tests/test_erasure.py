"""Tests for erasure: user data deletion and receipt."""

from __future__ import annotations

from dpdp_shield.domain.models import ErasureReceipt, RetainedRecord
from dpdp_shield.domain.ports import ErasureStore
from dpdp_shield.services.erasure import erase_user


class _MemoryStore(ErasureStore):
    def __init__(self, user_id: str) -> None:
        self._user_id = user_id
        self.erased: list[str] = []

    def erase(self, end_user_id: str) -> ErasureReceipt:
        if end_user_id != self._user_id:
            return ErasureReceipt(deleted=[], retained=[])
        self.erased.append(end_user_id)
        return ErasureReceipt(
            deleted=["memory:doc1"],
            retained=[
                RetainedRecord(
                    what="audit log",
                    why="DPDP Rule 8(3)",
                    until_when="2027-05-13",
                )
            ],
        )


class _FailingStore(ErasureStore):
    def erase(self, end_user_id: str) -> ErasureReceipt:
        raise RuntimeError(f"secret failure for {end_user_id}")


def test_erasure_service_aggregates_stores():
    vault = _MemoryStore("user-x")

    receipt = erase_user("user-x", [vault])

    assert vault.erased == ["user-x"]
    assert set(receipt.deleted) == {"memory:doc1"}
    assert len(receipt.retained) == 1
    assert receipt.failed == []


def test_erasure_service_reports_failures_without_exception_text():
    receipt = erase_user("user-x", [_FailingStore()])

    assert receipt.deleted == []
    assert receipt.retained == []
    assert receipt.failed == ["_FailingStore: erasure failed"]
    assert "secret" not in repr(receipt)
    assert "user-x" not in repr(receipt)


def test_erasure_store_port():
    """Verify ErasureStore port interface only exposes scoped erase."""
    assert hasattr(ErasureStore, "erase")
    assert not hasattr(ErasureStore, "list_users")
    assert not hasattr(ErasureStore, "get_user_data")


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
    assert receipt.failed == []
