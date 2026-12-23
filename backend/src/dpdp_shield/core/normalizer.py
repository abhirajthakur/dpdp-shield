"""Text normalizer that preserves a map to original character positions.

Normalization converts messy input into a canonical form while keeping a mapping
from each normalized character back to its original index. This lets detectors
run on normalized text and have their spans projected back to the original text.
"""

from __future__ import annotations

_DEVANAGARI_DIGITS = "०१२३४५६७८९"
_ASCII_DIGITS = "0123456789"
_DEVANAGARI_TO_ASCII = {ord(d): ord(a) for d, a in zip(_DEVANAGARI_DIGITS, _ASCII_DIGITS)}


def normalize(text: str) -> tuple[str, list[int]]:
    """Normalize ``text`` and return ``(normalized, mapping)``.

    ``mapping[i]`` is the index in the original text of ``normalized[i]``.

    Normalization:
      * Devanagari digits (०-९) are converted to ASCII digits (0-9).
      * Text is lowercased.
      * Runs of whitespace are collapsed to a single space.
    """
    normalized_chars: list[str] = []
    mapping: list[int] = []
    prev_was_space = False

    for i, ch in enumerate(text):
        ch = ch.translate(_DEVANAGARI_TO_ASCII).lower()

        if ch.isspace():
            if prev_was_space:
                continue
            ch = " "
            prev_was_space = True
        else:
            prev_was_space = False

        normalized_chars.append(ch)
        mapping.append(i)

    return "".join(normalized_chars), mapping


def project_span(
    start: int, end: int, mapping: list[int], original_length: int
) -> tuple[int, int]:
    """Project a normalized span ``[start, end)`` back to original coordinates.

    Returns ``(orig_start, orig_end)`` with ``orig_end`` exclusive.
    """
    if start < 0 or end > len(mapping) or start >= end:
        raise ValueError(f"Invalid normalized span [{start}, {end})")
    orig_start = mapping[start]
    # end is exclusive; the last normalized char is at end - 1
    orig_end = mapping[end - 1] + 1
    return orig_start, min(orig_end, original_length)
