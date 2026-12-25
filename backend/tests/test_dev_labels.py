"""Tests for the dev labelled dataset.

Verifies that every label matches its text, spans are well-formed and
non-overlapping, and all data is synthetic.
"""

import json
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "dev" / "messages.jsonl"


def _load_messages():
    with open(DATA_FILE, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_dev_dataset_has_200_messages():
    messages = _load_messages()
    assert len(messages) == 200, f"expected 200 messages, got {len(messages)}"
    ids = [m["id"] for m in messages]
    assert ids == sorted(ids), "messages should be ordered by id"


def test_every_label_matches_its_text():
    messages = _load_messages()
    for msg in messages:
        text = msg["text"]
        for span in msg["spans"]:
            start, end = span["start"], span["end"]
            assert 0 <= start < end <= len(text), (
                f"{msg['id']}: bad span [{start}, {end}) for text length {len(text)}"
            )
            assert text[start:end] == span["text"], (
                f"{msg['id']}: span text {span['text']!r} != "
                f"text[{start}:{end}] = {text[start:end]!r}"
            )
            assert span["kind"] in {
                "aadhaar",
                "pan",
                "phone",
                "upi",
                "bank",
                "email",
            }, f"{msg['id']}: unknown kind {span['kind']!r}"


def test_spans_do_not_overlap():
    messages = _load_messages()
    for msg in messages:
        spans = sorted(msg["spans"], key=lambda s: s["start"])
        for i in range(len(spans) - 1):
            assert spans[i]["end"] <= spans[i + 1]["start"], (
                f"{msg['id']}: overlapping spans {spans[i]} and {spans[i + 1]}"
            )


def test_traps_have_no_spans():
    messages = _load_messages()
    for msg in messages:
        if msg["kind"] == "trap":
            assert msg["spans"] == [], f"{msg['id']}: trap should have no spans"


def test_synthetic_only():
    """All PII values come from the defined synthetic pools only."""
    AADHAAR_POOL = {
        "1234 5678 9012",
        "1111 2222 3333",
        "9999 8888 7777",
        "5555 6666 7777",
        "1212 1212 1212",
        "4321 8765 4321",
        "1357 2468 1357",
        "2468 1357 2468",
    }
    PAN_POOL = {
        "ABCDE1234F",
        "XYZAB9876C",
        "PQRST5432L",
        "LMNOP1111M",
        "FGHIJ2222N",
        "KLMNO3333P",
        "STUVW4444Q",
        "RSTUV5555R",
    }
    PHONE_POOL = {
        "9876543210",
        "9123456789",
        "9988776655",
        "8765432109",
        "7766554433",
        "8901234567",
        "9090909090",
        "8888888888",
    }
    UPI_POOL = {
        "rahul@upi",
        "priya@paytm",
        "amit@ybl",
        "sneha@okaxis",
        "vikram@upi",
        "neha@upi",
        "raj@okicici",
        "pooja@upi",
    }
    BANK_POOL = {
        "1234567890",
        "9876543210",
        "1122334455",
        "5566778899",
        "2233445566",
    }
    EMAIL_POOL = {
        "user@example.com",
        "test@demo.org",
        "sample@fake.in",
        "demo@sample.net",
        "abc@xyz.com",
    }
    IFSC_POOL = {"SBIN0001234", "HDFC0005678", "ICICI0001111", "AXIS0002222", "PUNB0003333"}
    POOLS = {
        "aadhaar": AADHAAR_POOL,
        "pan": PAN_POOL,
        "phone": PHONE_POOL,
        "upi": UPI_POOL,
        "bank": BANK_POOL | IFSC_POOL,
        "email": EMAIL_POOL,
    }

    messages = _load_messages()
    for msg in messages:
        if msg["kind"] == "trap" or msg.get("messy"):
            # Traps have no PII spans; messy values are intentionally
            # transformed, so only the span-to-text match is checked elsewhere.
            continue
        pool = POOLS[msg["kind"]]
        for span in msg["spans"]:
            assert span["text"] in pool, (
                f"{msg['id']}: value {span['text']!r} not in synthetic pool"
            )


def test_messy_inputs_present():
    messages = _load_messages()
    messy = [m for m in messages if m.get("messy")]
    assert len(messy) >= 10, f"expected at least 10 messy messages, got {len(messy)}"
    # At least one Devanagari-digit and one spaced message
    devanagari = any("०" in m["text"] or "५" in m["text"] for m in messages)
    spaced = any(" " in "".join(s["text"] for s in m["spans"]) for m in messages)
    assert devanagari, "expected Devanagari-digit input"
    assert spaced, "expected spaced-digit input"
