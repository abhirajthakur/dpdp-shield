"""Tests for the tokenizer service (mask and restore)."""

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.domain.models import Token
from dpdp_shield.services.tokenizer import restore, tokenize, tokenize_with_spans


def test_tokenize_round_trip():
    text = "bhai mera aadhar no 1234 5678 9012 hai"
    masked, tokens, token_to_value = tokenize(
        text, [AadhaarDetector(), PANDetector(), PhoneDetector()]
    )
    assert "1234 5678 9012" not in masked
    assert "<AADHAAR_1>" in masked
    assert len(tokens) == 1
    assert tokens[0] == Token(kind="aadhaar", number=1)

    restored = restore(masked, token_to_value)
    assert restored == text


def test_tokenize_multiple_spans():
    text = "pan ABCDE1234F and phone 9876543210"
    masked, tokens, token_to_value = tokenize(
        text, [AadhaarDetector(), PANDetector(), PhoneDetector()]
    )
    assert "ABCDE1234F" not in masked
    assert "9876543210" not in masked
    assert "<PAN_1>" in masked
    assert "<PHONE_1>" in masked
    assert len(tokens) == 2

    restored = restore(masked, token_to_value)
    assert restored == text


def test_tokenize_no_pii_unchanged():
    text = "hello world, no PII here"
    masked, tokens, _token_to_value = tokenize(
        text, [AadhaarDetector(), PANDetector(), PhoneDetector()]
    )
    assert masked == text
    assert tokens == []


def test_cross_user_restore_blocked():
    text = "my aadhar is 1234 5678 9012"
    masked, tokens, token_to_value = tokenize(
        text, [AadhaarDetector(), PANDetector(), PhoneDetector()]
    )
    assert len(tokens) == 1

    # Without the original map, user-b cannot restore user-a's token.
    # Using an empty map leaves tokens as-is.
    restored_by_b = restore(masked, {})
    assert "<AADHAAR_1>" in restored_by_b

    # With the original map, user-a can restore.
    restored_by_a = restore(masked, token_to_value)
    assert restored_by_a == text


def test_unknown_token_left_as_is():
    text = "hello <AADHAAR_999> world"
    restored = restore(text, {})
    assert restored == text  # unknown token unchanged


def test_token_kind_uppercase():
    text = "pan ABCDE1234F"
    masked, tokens, _token_to_value = tokenize(text, [PANDetector()])
    assert tokens[0].kind == "pan"
    assert str(tokens[0]) == "<PAN_1>"
    assert masked == "pan <PAN_1>"


def test_literal_token_cannot_collide_with_generated_token():
    text = "pan ABCDE1234F and literal <PAN_1>"
    masked, tokens, token_to_value = tokenize(text, [PANDetector()])

    assert masked == "pan <PAN_2> and literal <PAN_1>"
    assert tokens[0] == Token(kind="pan", number=2)
    assert token_to_value == {"<PAN_2>": "ABCDE1234F"}
    assert restore(masked, token_to_value) == text


def test_tokenize_with_spans_reports_original_offsets_without_values():
    text = "hello pan ABCDE1234F!"
    masked, tokens, _token_to_value, spans = tokenize_with_spans(text, [PANDetector()])

    assert masked == "hello pan <PAN_1>!"
    assert len(spans) == len(tokens) == 1
    span = spans[0]
    assert span.kind == "pan"
    assert span.token == "<PAN_1>"
    assert text[span.start : span.end] == "ABCDE1234F"
    assert "ABCDE1234F" not in repr(span)
