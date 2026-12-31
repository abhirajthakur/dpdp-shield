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

from dpdp_shield.domain.models import MaskedSpan, Span, Token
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


def _detect_spans(text: str, detectors: Sequence[Detector]) -> list[Span]:
    all_spans: list[Span] = []
    for det in detectors:
        all_spans.extend(det.detect(text))
    return _non_overlapping(all_spans)


def _tokenize_many(
    texts: Sequence[str],
    detectors: Sequence[Detector],
) -> tuple[list[str], list[Token], dict[str, str], list[list[MaskedSpan]]]:
    reserved: set[str] = {
        match.group(0) for text in texts for match in _TOKEN_RE.finditer(text)
    }
    masked_texts: list[str] = []
    tokens: list[Token] = []
    token_to_value: dict[str, str] = {}
    spans_by_text: list[list[MaskedSpan]] = []
    kind_counters: dict[str, int] = {}

    for text in texts:
        spans = _detect_spans(text, detectors)
        masked_parts: list[str] = []
        text_spans: list[MaskedSpan] = []
        last_pos = 0
        for span in spans:
            kind_counters[span.kind] = kind_counters.get(span.kind, 0) + 1
            number = kind_counters[span.kind]
            token_str = f"<{span.kind.upper()}_{number}>"
            # Never reuse a token-shaped string the caller typed in any message.
            while token_str in reserved:
                kind_counters[span.kind] += 1
                number = kind_counters[span.kind]
                token_str = f"<{span.kind.upper()}_{number}>"
            reserved.add(token_str)

            tokens.append(Token(kind=span.kind, number=number))
            token_to_value[token_str] = span.value
            text_spans.append(
                MaskedSpan(
                    start=span.start,
                    end=span.end,
                    kind=span.kind,
                    token=token_str,
                )
            )

            masked_parts.append(text[last_pos : span.start])
            masked_parts.append(token_str)
            last_pos = span.end

        masked_parts.append(text[last_pos:])
        masked_texts.append("".join(masked_parts))
        spans_by_text.append(text_spans)

    return masked_texts, tokens, token_to_value, spans_by_text


def tokenize_many(
    texts: Sequence[str],
    detectors: Sequence[Detector],
) -> tuple[list[str], list[Token], dict[str, str]]:
    """Replace PII spans in each text with tokens using one shared token map.

    Returns ``(masked_texts, tokens, token_to_value)``. Token numbering is
    shared across all texts so the same token never maps to two values within
    one request. Literal token-shaped strings in the input are reserved and
    never used as generated tokens. Real values live only in the in-memory map
    and are discarded after the request.
    """
    masked_texts, tokens, token_to_value, _spans = _tokenize_many(texts, detectors)
    return masked_texts, tokens, token_to_value


def tokenize_with_spans(
    text: str,
    detectors: Sequence[Detector],
) -> tuple[str, list[Token], dict[str, str], list[MaskedSpan]]:
    """Tokenize one text and return safe span metadata alongside the map.

    Span ``start`` and ``end`` are Python code-point offsets into ``text``.
    """
    masked_texts, tokens, token_to_value, spans_by_text = _tokenize_many([text], detectors)
    return masked_texts[0], tokens, token_to_value, spans_by_text[0]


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
    masked_text, tokens, token_to_value, _spans = tokenize_with_spans(text, detectors)
    return masked_text, tokens, token_to_value


def restore(text: str, token_to_value: dict[str, str]) -> str:
    """Replace tokens in ``text`` with their original values from the map.

    Tokens not present in ``token_to_value`` are left as-is -- fail safe.
    """

    def replace(match: re.Match[str]) -> str:
        token_str = match.group(0)
        return token_to_value.get(token_str, token_str)

    return _TOKEN_RE.sub(replace, text)
