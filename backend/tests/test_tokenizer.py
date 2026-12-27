"""Tests for the tokenizer service (mask and restore)."""

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.domain.models import Token
from dpdp_shield.services.tokenizer import restore, tokenize


def test_tokenize_round_trip(vault):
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


def test_tokenize_multiple_spans(vault):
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


def test_tokenize_no_pii_unchanged(vault):
    text = "hello world, no PII here"
    masked, tokens = tokenize(
        text, "user-a", [AadhaarDetector(), PANDetector(), PhoneDetector()], vault
    )
    assert masked == text
    assert tokens == []


def test_cross_user_restore_blocked(vault):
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


def test_unknown_token_left_as_is(vault):
    text = "hello <AADHAAR_999> world"
    restored = restore(text, "user-a", vault)
    assert restored == text  # unknown token unchanged


def test_token_kind_uppercase(vault):
    text = "pan ABCDE1234F"
    masked, tokens = tokenize(text, "user-a", [PANDetector()], vault)
    assert tokens[0].kind == "pan"
    assert str(tokens[0]) == "<PAN_1>"
    assert masked == "pan <PAN_1>"
