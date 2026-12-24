"""Tests for the encrypted SQLite vault."""

import os
import tempfile

import pytest

from dpdp_shield.adapters.stores.vault import SQLiteVault


@pytest.fixture
def vault():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    yield SQLiteVault(db_path=path, encryption_key="BD-tc3WGbYjfCEoBUbU9IbYY9ghKG-VcyjOVk5119x8=")
    os.unlink(path)


def test_store_and_retrieve_round_trip(vault):
    token = vault.store("user-a", "aadhaar", "1234 5678 9012")
    assert token == "<AADHAAR_1>"
    assert vault.retrieve("user-a", token) == "1234 5678 9012"


def test_token_format(vault):
    t1 = vault.store("user-a", "pan", "ABCDE1234F")
    t2 = vault.store("user-a", "phone", "9876543210")
    assert t1 == "<PAN_1>"
    assert t2 == "<PHONE_1>"


def test_cross_user_isolation(vault):
    token = vault.store("user-a", "aadhaar", "1234 5678 9012")
    # Another user cannot retrieve the token.
    assert vault.retrieve("user-b", token) is None


def test_unknown_token_returns_none(vault):
    assert vault.retrieve("user-a", "<AADHAAR_999>") is None


def test_delete_user_removes_entries(vault):
    vault.store("user-a", "aadhaar", "1234 5678 9012")
    vault.store("user-a", "pan", "ABCDE1234F")
    vault.store("user-b", "aadhaar", "9999 8888 7777")

    deleted = vault.delete_user("user-a")
    assert deleted == 2

    assert vault.retrieve("user-a", "<AADHAAR_1>") is None
    assert vault.retrieve("user-a", "<PAN_1>") is None
    # user-b untouched.
    assert vault.retrieve("user-b", "<AADHAAR_1>") == "9999 8888 7777"


def test_encrypted_at_rest(vault):
    """Raw value must not appear in SQLite as plaintext."""
    import sqlite3

    value = "super-secret-value-12345"
    token = vault.store("user-a", "aadhaar", value)

    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    # Re-open the same vault DB file directly.
    conn = sqlite3.connect(vault._db_path)
    row = conn.execute(
        "SELECT encrypted_value FROM vault_entries WHERE token = ?", (token,)
    ).fetchone()
    conn.close()
    os.unlink(path)

    assert row is not None
    assert value.encode() != row[0].encode()
    assert value not in row[0]
