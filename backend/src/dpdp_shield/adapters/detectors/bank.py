"""Bank account detector: 7–22 digit run with account context words.

Length range avoids over-matching short order IDs / amounts while covering
real account numbers. Tolerates spaces, O-for-0 and Devanagari digits.
Trailing spaces are trimmed and 12-digit numbers (Aadhaar length) are
excluded. Context word required.
"""

from __future__ import annotations

import re

from dpdp_shield.domain.models import Span
from dpdp_shield.domain.ports import Detector

_KIND = "bank"
_CONTEXT = ("account", "खाता", "bank account", "acc", "a/c", "account number")
_WINDOW = 20

_MIN_LEN = 7
_MAX_LEN = 22

# 12-digit numbers are Aadhaar, not bank accounts.
_EXCLUDE_LEN = 12

_DEVANAGARI = "०१२३४५६७८९"
_D2A = str.maketrans(_DEVANAGARI, "0123456789")
_O2Z = str.maketrans("Oo", "00")

_ACCOUNT_RE = re.compile(r"[\d०-९][\d०-९\sOo]{5,}")


def _has_context(text: str, start: int, end: int) -> bool:
    """Check for context words outside the matched span."""
    window = (text[:start] + " " * (end - start) + text[end:]).lower()
    lo = max(0, start - _WINDOW)
    hi = min(len(text), end + _WINDOW)
    return any(cw in window[lo:hi] for cw in _CONTEXT)


class BankDetector(Detector):
    kind = _KIND

    def detect(self, text: str) -> list[Span]:
        spans: list[Span] = []
        norm = text.translate(_D2A)
        for m in _ACCOUNT_RE.finditer(norm):
            raw = m.group(0)
            # Treat O/o as zero, then drop spaces.
            digits = re.sub(r"\s", "", raw.translate(_O2Z))
            # 12-digit numbers are Aadhaar, not bank accounts.
            if len(digits) == _EXCLUDE_LEN:
                continue
            if not (_MIN_LEN <= len(digits) <= _MAX_LEN):
                continue
            if not digits.isdigit():
                continue
            # Don't fragment a longer digit run.
            if m.start() > 0 and norm[m.start() - 1].isdigit():
                continue
            if m.end() < len(norm) and norm[m.end()].isdigit():
                continue
            # Don't match digit runs that are part of an IFSC code
            # (preceded by 4 letters + 0, e.g. HDFC0005678).
            if m.start() >= 5:
                prefix = norm[m.start() - 5 : m.start()]
                if (
                    len(prefix) == 5
                    and prefix[:4].isalpha()
                    and prefix[4] == "0"
                ):
                    continue
            if _has_context(text, m.start(), m.end()):
                spans.append(Span(m.start(), m.end(), _KIND, text[m.start() : m.end()]))
        return spans
