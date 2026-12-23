"""Tests for the text normalizer and position mapping."""

from dpdp_shield.core.normalizer import normalize, project_span


def test_normalize_collapses_spaces():
    text = "a  b   c"
    normalized, mapping = normalize(text)
    assert normalized == "a b c"
    assert mapping == [0, 1, 3, 4, 7]


def test_normalize_devanagari_digits():
    text = "५५५५"
    normalized, mapping = normalize(text)
    assert normalized == "5555"
    assert mapping == [0, 1, 2, 3]


def test_normalize_mixed_spaces_and_devanagari():
    text = "a  ५५ b"
    normalized, mapping = normalize(text)
    assert normalized == "a 55 b"
    assert mapping == [0, 1, 3, 4, 5, 6]


def test_normalize_lowercases():
    text = "AADHAAR"
    normalized, mapping = normalize(text)
    assert normalized == "aadhaar"
    assert mapping == [0, 1, 2, 3, 4, 5, 6]


def test_project_span_whole_text():
    text = "a  b"
    normalized, mapping = normalize(text)  # "a b", mapping [0, 1, 3]
    orig_start, orig_end = project_span(0, len(normalized), mapping, len(text))
    assert orig_start == 0
    assert orig_end == len(text)


def test_project_span_roundtrip_value():
    text = "aadhar ५५५५ ५५५५"
    normalized, mapping = normalize(text)  # "aadhar 5555 5555"
    # normalized index of first "5555" block
    start = normalized.index("5555")
    end = start + 4
    orig_start, orig_end = project_span(start, end, mapping, len(text))
    assert text[orig_start:orig_end] == "५५५५"
