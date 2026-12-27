"""Tests for erasure: user data deletion and receipt."""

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


def test_vault_erase_removes_user_data(vault):
    vault.store("user-x", "aadhaar", "1234 5678 9012")
    vault.store("user-x", "phone", "9876543210")
    vault.store("user-y", "aadhaar", "9999 8888 7777")

    _ = vault.erase("user-x")
    assert "user-x" not in vault.list_users()
    assert vault.retrieve("user-x", "<AADHAAR_1>") is None
    # user-y untouched
    assert vault.retrieve("user-y", "<AADHAAR_1>") == "9999 8888 7777"


def test_erasure_service_aggregates_stores(vault):
    vault.store("user-x", "aadhaar", "1234 5678 9012")
    other = _MemoryStore("user-x")

    receipt = erase_user("user-x", [vault, other])

    assert "user-x" not in vault.list_users()
    assert vault.retrieve("user-x", "<AADHAAR_1>") is None
    assert other.get_user_data("user-x") == []
    assert set(receipt.deleted) == {"vault:<AADHAAR_1>", "memory:doc1"}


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
        deleted=["vault:AADHAAR_1", "other:doc1"],
        retained=[
            RetainedRecord(
                what="audit log",
                why="DPDP Rule 8(3)",
                until_when="2027-05-13",
            )
        ],
    )
    assert len(receipt.deleted) == 2
    assert len(receipt.retained) == 1
    assert receipt.retained[0].why == "DPDP Rule 8(3)"
