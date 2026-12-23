"""Domain models for DPDP Shield.

The domain layer imports no other project module and no FastAPI, Groq or Chroma.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    """A detected span of text.

    ``start`` and ``end`` are character offsets (end exclusive) in the text being
    scanned. ``kind`` is the PII type label and ``value`` is the matched text.
    """

    start: int
    end: int
    kind: str
    value: str
