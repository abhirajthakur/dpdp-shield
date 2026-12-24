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


@dataclass(frozen=True)
class Token:
    """A token placeholder that replaces a PII value in text.

    ``kind`` is the PII type label (e.g. ``aadhaar``) and ``number`` is a
    per-user sequence number. The string form is ``<KIND_N>`` (e.g.
    ``<AADHAAR_1>``). A Token never holds the real value -- that lives only
    in the encrypted vault.
    """

    kind: str
    number: int

    def __str__(self) -> str:
        return f"<{self.kind.upper()}_{self.number}>"
