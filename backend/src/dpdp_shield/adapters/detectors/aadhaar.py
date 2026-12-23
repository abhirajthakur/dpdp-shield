"""Aadhaar detector: 12-digit number, Verhoeff checksum, context words.

Detection uses regex (digit clusters), the Verhoeff checksum, and nearby
context words (``aadhar``/``aadhaar``). Per the DPDP Shield privacy rule, a
likely Aadhaar near words like ``aadhar`` is masked even if the checksum fails.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "aadhaar"
_CONTEXT = ("aadhar", "aadhaar", "aadhar card", "aadhaar card", "आधार", "आधार कार्ड")
_WINDOW = 30

# Devanagari digits map one-to-one to ASCII digits, so translating preserves
# character positions, letting us run detection on the translated text and
# report spans directly against the original.
_DEVANAGARI = "०१२३४५६७८९"
_D2A = str.maketrans(_DEVANAGARI, "0123456789")

# Verhoeff algorithm tables (dihedral group D5).
_D = (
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
_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


def _verhoeff_valid(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def _has_context(text: str, start: int, end: int) -> bool:
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    window = text[lo:hi].lower()
    return any(cw in window for cw in _CONTEXT)


_CANDIDATE = re.compile(r"[0-9०-९][0-9०-९\s]{6,}[0-9०-९]|[0-9०-९]{10,}")


class AadhaarDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        norm = text.translate(_D2A)
        spans: list[Span] = []
        for m in _CANDIDATE.finditer(norm):
            raw = m.group(0)
            digits = re.sub(r"\s", "", raw)
            if len(digits) != 12 or not digits.isdigit():
                continue
            # Don't fragment a longer digit run.
            if m.start() > 0 and norm[m.start() - 1].isdigit():
                continue
            if m.end() < len(norm) and norm[m.end()].isdigit():
                continue
            valid = _verhoeff_valid(digits)
            if valid or _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, text[m.start() : m.end()]))
        return spans
