"""Tests for the Aadhaar, PAN and phone detectors."""

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector


def _text_spans(text: str, spans) -> list[str]:
    return [text[s.start : s.end] for s in spans]


def test_aadhaar_spaced_with_context():
    det = AadhaarDetector()
    spans = det.detect("bhai mera aadhar no 1234 5678 9012 hai")
    assert _text_spans("bhai mera aadhar no 1234 5678 9012 hai", spans) == [
        "1234 5678 9012"
    ]


def test_aadhaar_continuous_with_context():
    det = AadhaarDetector()
    spans = det.detect("meri aadhar number 111122223333 hai")
    assert spans and spans[0].kind == "aadhaar"


def test_aadhaar_devanagari_digits():
    det = AadhaarDetector()
    spans = det.detect("aadhar card १२३४ ५६७८ ९०१२ hai")
    assert spans and spans[0].kind == "aadhaar"


def test_aadhaar_no_context_skips_invalid_checksum():
    det = AadhaarDetector()
    # 12 digits with no aadhar context and invalid Verhoeff checksum -> skip.
    spans = det.detect("my number is 1234 5678 9012 now")
    assert spans == []


def test_aadhaar_no_context_valid_checksum_emits():
    det = AadhaarDetector()
    # Verhoeff tables matching the detector (reversed processing, i % 8).
    D = (
        (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
        (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
        (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
        (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
        (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
        (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
        (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
        (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
        (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
        (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
    )
    P = (
        (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
        (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
        (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
        (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
        (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
        (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
        (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
        (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
    )

    def valid(digits: str) -> bool:
        c = 0
        for i, ch in enumerate(reversed(digits)):
            c = D[c][P[i % 8][int(ch)]]
        return c == 0

    prefix = "12345678901"
    check = next(str(c) for c in range(10) if valid(prefix + str(c)))
    full = prefix + check
    spans = det.detect("number is " + full)
    assert spans and spans[0].kind == "aadhaar"


def test_aadhaar_13_digits_skipped():
    det = AadhaarDetector()
    spans = det.detect("aadhar 1234567890123 here")
    assert spans == []


def test_pan_with_context():
    det = PANDetector()
    spans = det.detect("meri pan card ABCDE1234F hai")
    assert _text_spans("meri pan card ABCDE1234F hai", spans) == ["ABCDE1234F"]


def test_pan_no_context_skipped():
    det = PANDetector()
    spans = det.detect("code ABCDE1234F end")
    assert spans == []


def test_pan_wrong_format_skipped():
    det = PANDetector()
    spans = det.detect("pan ABCDE12345 hai")  # 5 digits at end -> no match
    assert spans == []


def test_pan_spaced_with_context():
    det = PANDetector()
    spans = det.detect("meri pan card L M N O P 1 1 1 1 M hai")
    assert spans and spans[0].kind == "pan"


def test_phone_with_context():
    det = PhoneDetector()
    spans = det.detect("mere phone number 9876543210 hai")
    assert _text_spans("mere phone number 9876543210 hai", spans) == [
        "9876543210"
    ]


def test_phone_spaced_with_context():
    det = PhoneDetector()
    spans = det.detect("call karo 9876 543210 par bhai")
    assert spans and spans[0].kind == "phone"


def test_phone_devanagari_digits():
    det = PhoneDetector()
    spans = det.detect("meri contact number ८९०१२३४५६७ hai")
    assert spans and spans[0].kind == "phone"


def test_phone_o_for_zero_with_context():
    det = PhoneDetector()
    spans = det.detect("meri contact number 87654321O9 hai")
    assert spans and spans[0].kind == "phone"


def test_phone_msg_context():
    det = PhoneDetector()
    spans = det.detect("8888888888 pe msg karo")
    assert spans and spans[0].kind == "phone"


def test_phone_no_context_skipped():
    det = PhoneDetector()
    spans = det.detect("code is 9876543210 end")
    assert spans == []


def test_phone_11_digits_skipped():
    det = PhoneDetector()
    spans = det.detect("phone 98765432105 here")
    assert spans == []


def test_traps_not_detected():
    det_a = AadhaarDetector()
    det_p = PANDetector()
    det_ph = PhoneDetector()
    traps = [
        "mera order id ORD-998877 hai",
        "utr number UTR5678901234 hai",
        "amount ₹5000 hai",
        "order #12345 pending hai",
    ]
    for t in traps:
        assert det_a.detect(t) == [], t
        assert det_p.detect(t) == [], t
        assert det_ph.detect(t) == [], t
