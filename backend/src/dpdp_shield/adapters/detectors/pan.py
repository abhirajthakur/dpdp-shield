"""PAN detector: 10-char alphanumeric pattern plus context words.

Pattern: five uppercase letters, four digits, one uppercase letter
(e.g. ``ABCDE1234F``). Tolerates spaces between characters. A nearby
``pan``/``पैन`` context word is required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "pan"
_CONTEXT = ("pan", "pan card", "पैन")
_WINDOW = 30

# Candidate cluster: a letter/digit run with possible internal spaces,
# long enough to hold a PAN once spaces are removed.
_CANDIDATE = re.compile(r"[A-Z][A-Z\s0-9]{7,}[A-Z0-9]")
_PAN_CORE = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")


def _has_context(text: str, start: int, end: int) -> bool:
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    window = text[lo:hi].lower()
    return any(cw in window for cw in _CONTEXT)


class PANDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        spans: list[Span] = []
        for m in _CANDIDATE.finditer(text):
            raw = m.group(0)
            compact = re.sub(r"\s", "", raw)
            if not _PAN_CORE.fullmatch(compact):
                continue
            # Don't fragment a longer alphanumeric run.
            if m.start() > 0 and text[m.start() - 1].isalnum():
                continue
            if m.end() < len(text) and text[m.end()].isalnum():
                continue
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, raw))
        return spans
