"""Session lifecycle: issue, resolve and revoke opaque session tokens."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from dpdp_shield.domain.models import UserSession
from dpdp_shield.domain.ports import SessionStore

SESSION_TOKEN_BYTES = 32


def hash_session_token(token: str) -> str:
    """Return the SHA-256 hex digest stored for a session token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_session(
    session_store: SessionStore,
    user_id: uuid.UUID,
    max_lifetime: timedelta,
    now: datetime | None = None,
) -> tuple[str, UserSession]:
    """Create a session and return ``(raw_token, session)``."""
    created_at = now or datetime.now(timezone.utc)
    token = secrets.token_urlsafe(SESSION_TOKEN_BYTES)
    session = session_store.create_session(
        user_id=user_id,
        token_hash=hash_session_token(token),
        created_at=created_at,
        last_seen_at=created_at,
        expires_at=created_at + max_lifetime,
    )
    return token, session


def resolve_session(
    session_store: SessionStore,
    token: str | None,
    idle_timeout: timedelta,
    now: datetime | None = None,
) -> UserSession | None:
    """Return the active session for ``token``, updating its last-seen time.

    Expired and idle sessions are deleted and return ``None``.
    """
    if not token:
        return None
    session = session_store.get_session_by_token_hash(hash_session_token(token))
    if session is None:
        return None
    current = now or datetime.now(timezone.utc)
    if current >= session.expires_at or current >= session.last_seen_at + idle_timeout:
        session_store.delete_session(session.id)
        return None
    session_store.touch_session(session.id, current)
    return session


def revoke_session(
    session_store: SessionStore,
    token: str | None,
) -> None:
    """Delete the session for ``token`` if it exists."""
    if not token:
        return
    session = session_store.get_session_by_token_hash(hash_session_token(token))
    if session is not None:
        session_store.delete_session(session.id)
