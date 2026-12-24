"""Tests for UPI, email, bank account and IFSC detectors."""

from dpdp_shield.adapters.detectors.bank import BankDetector
from dpdp_shield.adapters.detectors.email import EmailDetector
from dpdp_shield.adapters.detectors.ifsc import IFSCDetector
from dpdp_shield.adapters.detectors.upi import UPIDetector


def _text_spans(text: str, spans) -> list[str]:
    return [text[s.start : s.end] for s in spans]


def _first_kind(text: str, det) -> str:
    spans = det.detect(text)
    return spans[0].kind if spans else ""


# --- UPI ---

def test_upi_alpha_handle():
    det = UPIDetector()
    spans = det.detect("meri upi id rahul@upi hai")
    assert _text_spans("meri upi id rahul@upi hai", spans) == ["rahul@upi"]


def test_upi_numeric_handle():
    det = UPIDetector()
    spans = det.detect("12345678@paytm pe upi bhejo")
    assert spans and spans[0].kind == "upi"


def test_upi_gpay():
    det = UPIDetector()
    spans = det.detect("amit@gpay se payment aaye hain")
    assert spans and spans[0].kind == "upi"


def test_upi_phonepe():
    det = UPIDetector()
    spans = det.detect("priya@phonepe par payment kar do")
    assert spans and spans[0].kind == "upi"


def test_upi_no_context_skipped():
    det = UPIDetector()
    spans = det.detect("code is rahul@upi end")
    assert spans == []


def test_upi_not_confused_with_email():
    det = UPIDetector()
    spans = det.detect("meri email user@example.com hai")
    assert spans == []


# --- Email ---

def test_email_with_context():
    det = EmailDetector()
    spans = det.detect("meri email id user@example.com hai")
    assert _text_spans("meri email id user@example.com hai", spans) == [
        "user@example.com"
    ]


def test_email_no_context_skipped():
    det = EmailDetector()
    spans = det.detect("contact user@example.com end")
    assert spans == []


def test_email_not_confused_with_upi():
    det = EmailDetector()
    spans = det.detect("upi id rahul@upi hai")
    assert spans == []


def test_email_multiple_dots():
    det = EmailDetector()
    spans = det.detect("mail me at test@demo.org")
    assert spans and spans[0].kind == "email"


# --- Bank account ---

def test_bank_with_context():
    det = BankDetector()
    spans = det.detect("bank account 1234567890 hai IFSC SBIN0001234")
    assert spans and spans[0].kind == "bank"


def test_bank_no_context_skipped():
    det = BankDetector()
    spans = det.detect("code 1234567890 end")
    assert spans == []


def test_bank_devanagari_context():
    det = BankDetector()
    spans = det.detect("मेरा खाता 1122334455 hai")
    assert spans and spans[0].kind == "bank"


# --- IFSC ---

def test_ifsc_with_context():
    det = IFSCDetector()
    spans = det.detect("IFSC SBIN0001234 hai")
    assert _text_spans("IFSC SBIN0001234 hai", spans) == ["SBIN0001234"]


def test_ifsc_no_context_skipped():
    det = IFSCDetector()
    spans = det.detect("code SBIN0001234 end")
    assert spans == []


# --- Traps ---

def test_traps_not_detected():
    det_u = UPIDetector()
    det_e = EmailDetector()
    det_b = BankDetector()
    det_i = IFSCDetector()
    traps = [
        "mera order id ORD-998877 hai",
        "utr number UTR5678901234 hai",
        "amount ₹5000 hai",
        "order #12345 pending hai",
    ]
    for t in traps:
        assert det_u.detect(t) == [], t
        assert det_e.detect(t) == [], t
        assert det_b.detect(t) == [], t
        assert det_i.detect(t) == [], t
