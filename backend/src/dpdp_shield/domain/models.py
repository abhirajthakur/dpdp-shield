"""Domain models for DPDP Shield.

The domain layer imports no other project module and no FastAPI, Groq or database library.
"""

from __future__ import annotations

import uuid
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


@dataclass(frozen=True)
class AuditEntry:
    """An immutable audit log entry.

    Only masked text is recorded -- never raw PII. Every entry carries an
    ``api_key_id`` and ``user_id`` so audit records can be scoped to an API key and user.
    """

    api_key_id: uuid.UUID
    user_id: str
    purpose: str
    consent_ref: str
    masked_text: str
    tokens_count: int
    timestamp: str
    decision: str  # "allow" or "block"
    reason: str = ""  # explanation when decision is "block"


@dataclass(frozen=True)
class User:
    """An internal platform user who owns API keys."""

    id: uuid.UUID
    email: str


@dataclass(frozen=True)
class ChatMessage:
    """One message in an OpenAI-style chat conversation."""

    role: str
    content: str


@dataclass(frozen=True)
class RetainedRecord:
    """A record that must be retained after erasure.

    ``what`` describes the record, ``why`` gives the legal basis, and
    ``until_when`` is the date until which it must be kept.
    """

    what: str
    why: str
    until_when: str


@dataclass(frozen=True)
class ErasureReceipt:
    """Receipt from erasing a user's data.

    ``deleted`` lists what was removed, ``retained`` lists what must be kept
    (with why and until when). Records that must be retained per DPDP Rule
    8(3) move to restricted storage for at least one year.
    """

    deleted: list[str]
    retained: list[RetainedRecord]
