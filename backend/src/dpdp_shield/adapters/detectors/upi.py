"""UPI detector: ``handle@bank`` where bank has no dot.

Distinguished from email by the absence of a dot in the domain part
(e.g. ``rahul@upi``, ``12345678@paytm``, ``amit@gpay``). Tolerates spaces
between characters (``r a j @ o k i c i c i``). A nearby UPI context word
is required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "upi"
_CONTEXT = ("upi", "upi id", "पैसे", "भेजो", "payment", "pay")
_WINDOW = 30

# Handle: non-spaced ([\w.+-]+) or spaced single chars (\w(?:\s+[\w.+-])*)
# Bank: spaced single chars FIRST (\w(?:\s+[\w-])*), then non-spaced ([\w-]+)
_UPI_RE = re.compile(
    r"\b(?:[\w.+-]+|\w(?:\s+[\w.+-])*)\s*@\s*(?:\w(?:\s+[\w-])*|[\w-]+)\b"
)
_STRIP_SPACES = re.compile(r"\s+")


def _is_email_domain(domain: str) -> bool:
    """Return True if ``domain`` looks like an email host (contains a dot)."""
    return "." in domain


def _has_context(text: str, start: int, end: int) -> bool:
    """Check for context words outside the matched span."""
    window = (text[:start] + " " * (end - start) + text[end:]).lower()
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    return any(cw in window[lo:hi] for cw in _CONTEXT)


class UPIDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        spans: list[Span] = []
        for m in _UPI_RE.finditer(text):
            raw = m.group(0)
            compact = _STRIP_SPACES.sub("", raw)
            handle, _, bank = compact.rpartition("@")
            if not handle or not bank:
                continue
            # Explicitly exclude email hosts (dot after @).
            if _is_email_domain(bank):
                continue
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, raw))
        return spans
