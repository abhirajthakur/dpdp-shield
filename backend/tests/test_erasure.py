"""Tests for erasure: user data deletion and receipt."""

import os
import shutil
import tempfile

from dpdp_shield.adapters.stores.chroma import ChromaStore
from dpdp_shield.adapters.stores.vault import SQLiteVault
from dpdp_shield.domain.models import ErasureReceipt, RetainedRecord
from dpdp_shield.domain.ports import ErasureStore
from dpdp_shield.services.erasure import erase_user


def _vault():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    vault = SQLiteVault(
        db_path=path, encryption_key="BD-tc3WGbYjfCEoBUbU9IbYY9ghKG-VcyjOVk5119x8="
    )
    return vault, path


def _chroma():
    path = tempfile.mkdtemp()
    store = ChromaStore(path=path)
    return store, path


def test_vault_erase_removes_user_data():
    vault, path = _vault()
    try:
        vault.store("user-x", "aadhaar", "1234 5678 9012")
        vault.store("user-x", "phone", "9876543210")
        vault.store("user-y", "aadhaar", "9999 8888 7777")

        _ = vault.erase("user-x")
        assert "user-x" not in vault.list_users()
        assert vault.retrieve("user-x", "<AADHAAR_1>") is None
        # user-y untouched
        assert vault.retrieve("user-y", "<AADHAAR_1>") == "9999 8888 7777"
    finally:
        os.unlink(path)


def test_chroma_erase_removes_user_data():
    store, path = _chroma()
    try:
        # Store some masked text for user-x
        store._collection.add(
            documents=["<AADHAAR_1>", "<PHONE_1>"],
            metadatas=[{"user_id": "user-x"}, {"user_id": "user-x"}],
            ids=["doc1", "doc2"],
        )
        # Store some for user-y
        store._collection.add(
            documents=["<PAN_1>"],
            metadatas=[{"user_id": "user-y"}],
            ids=["doc3"],
        )

        _ = store.erase("user-x")
        assert "user-x" not in store.list_users()
        assert store.get_user_data("user-x") == []
        # user-y untouched
        assert len(store.get_user_data("user-y")) == 1
    finally:
        shutil.rmtree(path, ignore_errors=True)


def test_erasure_service_aggregates_stores():
    vault, vpath = _vault()
    store, cpath = _chroma()
    try:
        vault.store("user-x", "aadhaar", "1234 5678 9012")
        store._collection.add(
            documents=["<AADHAAR_1>"],
            metadatas=[{"user_id": "user-x"}],
            ids=["doc1"],
        )

        _ = erase_user("user-x", [vault, store])

        assert "user-x" not in vault.list_users()
        assert vault.retrieve("user-x", "<AADHAAR_1>") is None
        assert store.get_user_data("user-x") == []
    finally:
        os.unlink(vpath)
        shutil.rmtree(cpath, ignore_errors=True)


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
        deleted=["vault:AADHAAR_1", "chroma:doc1"],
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