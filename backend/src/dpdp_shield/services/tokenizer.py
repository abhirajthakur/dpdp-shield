"""Tokenize and restore PII using registered detectors and the vault.

Pipeline role: ``detect -> tokenize`` (mask) and ``restore`` (unmask).

``tokenize`` replaces detected PII spans with tokens (``<KIND_N>``) and stores
the real values encrypted in the vault, scoped by ``user_id``.
``restore`` replaces tokens with their original values, but only for the user
who owns them.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from dpdp_shield.domain.models import Span, Token
from dpdp_shield.domain.ports import Detector, Vault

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
    user_id: str,
    detectors: Sequence[Detector],
    vault: Vault,
) -> tuple[str, list[Token]]:
    """Replace PII spans in ``text`` with tokens stored in the vault.

    Returns ``(masked_text, tokens)`` where ``masked_text`` has each PII span
    replaced by a token like ``<AADHAAR_1>`` and ``tokens`` lists the tokens
    created (in order of appearance). Real values live only in the vault.
    """
    all_spans: list[Span] = []
    for det in detectors:
        all_spans.extend(det.detect(text))

    spans = _non_overlapping(all_spans)

    masked_parts: list[str] = []
    tokens: list[Token] = []
    last_pos = 0

    for span in spans:
        token_str = vault.store(user_id, span.kind, span.value)
        match = re.search(r"_(\d+)>", token_str)
        number = int(match.group(1)) if match else len(tokens) + 1
        token = Token(kind=span.kind, number=number)
        tokens.append(token)

        masked_parts.append(text[last_pos : span.start])
        masked_parts.append(token_str)
        last_pos = span.end

    masked_parts.append(text[last_pos:])
    return "".join(masked_parts), tokens


def restore(text: str, user_id: str, vault: Vault) -> str:
    """Replace tokens in ``text`` with their original values for ``user_id``.

    Tokens not owned by ``user_id`` (or unknown) are left as-is -- fail safe.
    """

    def replace(match: re.Match[str]) -> str:
        token_str = match.group(0)
        value = vault.retrieve(user_id, token_str)
        return value if value is not None else token_str

    return _TOKEN_RE.sub(replace, text)
