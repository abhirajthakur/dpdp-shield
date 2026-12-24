"""IFSC detector: 11-char ``AAAA0NNNNNN`` with IFSC context words.

Example: ``SBIN0001234``. Reported as kind ``bank`` since IFSC codes are
bank details. A nearby ``ifsc``/``बैंक``/``branch`` context word is required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "bank"
_CONTEXT = ("ifsc", "बैंक", "branch", "ifs code")
_WINDOW = 30

_IFSC_RE = re.compile(r"\b[A-Z]{4,5}0[A-Z0-9]{6}\b")


def _has_context(text: str, start: int, end: int) -> bool:
    """Check for context words outside the matched span."""
    window = (text[:start] + " " * (end - start) + text[end:]).lower()
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    return any(cw in window[lo:hi] for cw in _CONTEXT)


class IFSCDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        spans: list[Span] = []
        for m in _IFSC_RE.finditer(text):
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, m.group(0)))
        return spans
