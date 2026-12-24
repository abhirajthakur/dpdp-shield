"""Tests for the tokenizer service (mask and restore)."""

import os
import tempfile

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.stores.vault import SQLiteVault
from dpdp_shield.domain.models import Token
from dpdp_shield.services.tokenizer import restore, tokenize


def _vault():
    fd, path = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    vault = SQLiteVault(
        db_path=path, encryption_key="BD-tc3WGbYjfCEoBUbU9IbYY9ghKG-VcyjOVk5119x8="
    )
    return vault, path


def test_tokenize_round_trip():
    vault, path = _vault()
    try:
        text = "bhai mera aadhar no 1234 5678 9012 hai"
        masked, tokens = tokenize(
            text, "user-a", [AadhaarDetector(), PANDetector(), PhoneDetector()], vault
        )
        assert "1234 5678 9012" not in masked
        assert "<AADHAAR_1>" in masked
        assert len(tokens) == 1
        assert tokens[0] == Token(kind="aadhaar", number=1)

        restored = restore(masked, "user-a", vault)
        assert restored == text
    finally:
        os.unlink(path)


def test_tokenize_multiple_spans():
    vault, path = _vault()
    try:
        text = "pan ABCDE1234F and phone 9876543210"
        masked, tokens = tokenize(
            text, "user-a", [AadhaarDetector(), PANDetector(), PhoneDetector()], vault
        )
        assert "ABCDE1234F" not in masked
        assert "9876543210" not in masked
        assert "<PAN_1>" in masked
        assert "<PHONE_1>" in masked
        assert len(tokens) == 2

        restored = restore(masked, "user-a", vault)
        assert restored == text
    finally:
        os.unlink(path)


def test_tokenize_no_pii_unchanged():
    vault, path = _vault()
    try:
        text = "hello world, no PII here"
        masked, tokens = tokenize(
            text, "user-a", [AadhaarDetector(), PANDetector(), PhoneDetector()], vault
        )
        assert masked == text
        assert tokens == []
    finally:
        os.unlink(path)


def test_cross_user_restore_blocked():
    vault, path = _vault()
    try:
        text = "my aadhar is 1234 5678 9012"
        masked, tokens = tokenize(
            text, "user-a", [AadhaarDetector(), PANDetector(), PhoneDetector()], vault
        )
        assert len(tokens) == 1

        # user-b cannot restore user-a's token.
        restored_by_b = restore(masked, "user-b", vault)
        assert "<AADHAAR_1>" in restored_by_b

        # user-a can restore.
        restored_by_a = restore(masked, "user-a", vault)
        assert restored_by_a == text
    finally:
        os.unlink(path)


def test_unknown_token_left_as_is():
    vault, path = _vault()
    try:
        text = "hello <AADHAAR_999> world"
        restored = restore(text, "user-a", vault)
        assert restored == text  # unknown token unchanged
    finally:
        os.unlink(path)


def test_token_kind_uppercase():
    vault, path = _vault()
    try:
        text = "pan ABCDE1234F"
        masked, tokens = tokenize(text, "user-a", [PANDetector()], vault)
        assert tokens[0].kind == "pan"
        assert str(tokens[0]) == "<PAN_1>"
        assert masked == "pan <PAN_1>"
    finally:
        os.unlink(path)
