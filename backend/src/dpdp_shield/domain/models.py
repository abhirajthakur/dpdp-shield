"""Domain models for DPDP Shield.

The domain layer imports no other project module and no FastAPI, Groq or database library.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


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
class MaskedSpan:
    """Safe metadata about one masked span, without the real value.

    ``start`` and ``end`` are original-text character offsets (end exclusive)
    in Python code points. ``token`` is the placeholder that replaced the span.
    """

    start: int
    end: int
    kind: str
    token: str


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
class PiiCount:
    """Number of masked spans of one PII type in a chat call."""

    kind: str
    count: int


@dataclass(frozen=True)
class AuditEntry:
    """An immutable audit log entry.

    Only metadata and PII counts are recorded -- never message text or raw
    PII. Every entry carries the owning platform user and API key so it can
    be scoped and retained as evidence.
    """

    owner_user_id: uuid.UUID
    api_key_id: uuid.UUID
    end_user_id: str | None
    purpose: str | None
    consent_ref: str | None
    provider: str
    model: str
    pii_counts: tuple[PiiCount, ...]
    status: str  # "sent", "blocked", "failed" or "erased"
    timestamp: datetime
    reason_code: str = ""


@dataclass(frozen=True)
class ApiKeyPrincipal:
    """An authenticated API key and the platform user that owns it."""

    api_key_id: uuid.UUID
    owner_user_id: uuid.UUID


@dataclass(frozen=True)
class User:
    """An internal platform user who owns API keys."""

    id: uuid.UUID
    email: str


@dataclass(frozen=True)
class UserSession:
    """A server-side browser session for an internal platform user."""

    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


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

    ``deleted`` lists what was removed from the API view, ``retained`` lists
    what must be kept (with why and until when), and ``failed`` lists any
    stores that could not complete erasure. Records that must be retained per
    DPDP Rule 8(3) stay in restricted storage for at least one year.
    """

    deleted: list[str]
    retained: list[RetainedRecord]
    failed: list[str] = field(default_factory=list)
