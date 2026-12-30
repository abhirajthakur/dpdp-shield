"""Tokenize and restore PII using registered detectors.

Pipeline role: ``detect -> tokenize`` (mask) and ``restore`` (unmask).

``tokenize`` replaces detected PII spans with tokens (``<KIND_N>``) and keeps
the real value in an in-memory map. ``restore`` replaces tokens with their
original values using the same in-memory map. The map is discarded after each
request -- DPDP Shield does not store end customer PII.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from dpdp_shield.domain.models import Span, Token
from dpdp_shield.domain.ports import Detector

_TOKEN_RE = re.compile(r"<([A-Z]+)_(\d+)>")


def _non_overlapping(spans: Sequence[Span]) -> list[Span]:
    """Return spans sorted by position, dropping any that overlap an earlier one."""
    ordered = sorted(spans, key=lambda s: (s.start, -(s.end - s.start)))
    selected: list[Span] = []
    last_end = -1
    for span in ordered:
        if span.start >= last_end:
            selected.append(span)
            last_end = span.end
    return selected


def tokenize(
    text: str,
    detectors: Sequence[Detector],
) -> tuple[str, list[Token], dict[str, str]]:
    """Replace PII spans in ``text`` with tokens.

    Returns ``(masked_text, tokens, token_to_value)`` where ``masked_text`` has
    each PII span replaced by a token like ``<AADHAAR_1>``, ``tokens`` lists the
    tokens created (in order of appearance), and ``token_to_value`` maps each
    token string to its original value for in-memory restoration.

    Real values live only in the in-memory map and are discarded after the
    request.
    """
    all_spans: list[Span] = []
    for det in detectors:
        all_spans.extend(det.detect(text))

    spans = _non_overlapping(all_spans)

    masked_parts: list[str] = []
    tokens: list[Token] = []
    token_to_value: dict[str, str] = {}
    last_pos = 0

    # Per-kind counters for token numbering within this request.
    kind_counters: dict[str, int] = {}

    for span in spans:
        kind_counters[span.kind] = kind_counters.get(span.kind, 0) + 1
        number = kind_counters[span.kind]
        token_str = f"<{span.kind.upper()}_{number}>"
        token = Token(kind=span.kind, number=number)
        tokens.append(token)
        token_to_value[token_str] = span.value

        masked_parts.append(text[last_pos : span.start])
        masked_parts.append(token_str)
        last_pos = span.end

    masked_parts.append(text[last_pos:])
    return "".join(masked_parts), tokens, token_to_value


def restore(text: str, token_to_value: dict[str, str]) -> str:
    """Replace tokens in ``text`` with their original values from the map.

    Tokens not present in ``token_to_value`` are left as-is -- fail safe.
    """

    def replace(match: re.Match[str]) -> str:
        token_str = match.group(0)
        return token_to_value.get(token_str, token_str)

    return _TOKEN_RE.sub(replace, text)
