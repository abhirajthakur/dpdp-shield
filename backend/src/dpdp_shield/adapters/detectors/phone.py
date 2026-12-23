"""Phone detector: 10-digit mobile starting with 6-9, plus context words.

Tolerates spaces between digits, Devanagari digits (positions preserved by
one-to-one translation) and ``O``/``o`` used for zero. A nearby
phone/mobile/contact/number/msg context word is required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "phone"
_CONTEXT = (
    "phone",
    "mobile",
    "contact",
    "call",
    "msg",
    "मोबाइल",
    "फोन",
)
_WINDOW = 30

_DEVANAGARI = "०१२३४५६७८९"
_D2A = str.maketrans(_DEVANAGARI, "0123456789")
_O2Z = str.maketrans("Oo", "00")

_CANDIDATE = re.compile(r"[6-9][0-9०-९\sOo]{7,}[0-9०-९Oo]|[6-9][0-9०-९Oo]{9}")


def _has_context(text: str, start: int, end: int) -> bool:
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    window = text[lo:hi].lower()
    return any(cw in window for cw in _CONTEXT)


class PhoneDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        norm = text.translate(_D2A)
        spans: list[Span] = []
        for m in _CANDIDATE.finditer(norm):
            raw = m.group(0)
            # Treat O/o as zero only inside this digit cluster, then drop spaces.
            digits = re.sub(r"\s", "", raw.translate(_O2Z))
            if len(digits) != 10 or not digits.isdigit():
                continue
            if digits[0] not in "6789":
                continue
            # Don't fragment a longer digit run.
            if m.start() > 0 and norm[m.start() - 1].isdigit():
                continue
            if m.end() < len(norm) and norm[m.end()].isdigit():
                continue
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, text[m.start() : m.end()]))
        return spans
