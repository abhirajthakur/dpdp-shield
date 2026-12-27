"""Tests for the encrypted Postgres vault."""

from sqlalchemy import text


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


def test_encrypted_at_rest(vault, test_engine):
    """Raw value must not appear in Postgres as plaintext."""
    value = "super-secret-value-12345"
    token = vault.store("user-a", "aadhaar", value)

    with test_engine.connect() as conn:
        row = conn.execute(
            text("SELECT encrypted_value FROM vault_entries WHERE token = :token"),
            {"token": token},
        ).fetchone()

    assert row is not None
    assert value.encode() != row[0].encode()
    assert value not in row[0]
