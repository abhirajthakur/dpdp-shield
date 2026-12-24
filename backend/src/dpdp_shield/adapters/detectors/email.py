"""Email detector: ``local@domain.tld`` where domain contains a dot.

Distinguished from UPI by requiring a dot in the domain part
(e.g. ``user@example.com``, ``test@demo.org``). Tolerates spaces between
characters (``a b c @ x y z . c o m``). A nearby email context word is
required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "email"
_CONTEXT = ("email", "इमेल", "मेल", "gmail", "mail", "email id")
_WINDOW = 30

# Handle: non-spaced or spaced single chars.
# Domain: one or more dot-separated parts, each non-spaced or spaced chars.
_EMAIL_RE = re.compile(
    r"\b(?:[\w.+-]+|\w(?:\s+[\w.+-])*)\s*@\s*"
    r"(?:[\w-]+|\w(?:\s+[\w-])*)"
    r"(?:\s*\.\s*(?:[\w-]+|\w(?:\s+[\w-])*))+\b"
)
_STRIP_SPACES = re.compile(r"\s+")


def _has_context(text: str, start: int, end: int) -> bool:
    """Check for context words outside the matched span."""
    window = (text[:start] + " " * (end - start) + text[end:]).lower()
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    return any(cw in window[lo:hi] for cw in _CONTEXT)


class EmailDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        spans: list[Span] = []
        for m in _EMAIL_RE.finditer(text):
            raw = m.group(0)
            compact = _STRIP_SPACES.sub("", raw)
            if "@" not in compact or "." not in compact.split("@", 1)[1]:
                continue
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, raw))
        return spans
