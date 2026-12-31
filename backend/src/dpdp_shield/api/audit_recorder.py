"""Request-scoped audit recording for chat calls.

The recorder guarantees exactly one audit row for every authenticated chat
call, including requests rejected before the route function runs. The first
append wins; a fallback row is written only if the pipeline did not record an
outcome.

This lives in the API layer because it is HTTP request-lifecycle glue: it
depends on FastAPI validation errors and dependency cleanup. The pipeline in
``services/`` only sees the domain ``AuditLog`` port.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Generator
from datetime import datetime, timezone
from typing import cast

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.orm import Session

from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.core.database import get_db
from dpdp_shield.core.logging import log_event
from dpdp_shield.domain.models import AuditEntry
from dpdp_shield.domain.ports import AuditLog
from dpdp_shield.registry import (
    build_api_key_store,
    build_audit_log,
    configured_llm_target,
)

_CHAT_PATHS = {"/api/chat", "/v1/chat/completions"}


class ChatAuditRecorder(AuditLog):
    """Decorate an audit store to record exactly one outcome per chat request."""

    def __init__(
        self,
        store: AuditLog,
        *,
        owner_user_id: uuid.UUID,
        api_key_id: uuid.UUID,
        fallback_provider: str,
        fallback_model: str,
        on_record: Callable[[], None] | None = None,
    ) -> None:
        self._store = store
        self._owner_user_id = owner_user_id
        self._api_key_id = api_key_id
        self._fallback_provider = fallback_provider
        self._fallback_model = fallback_model
        self._on_record = on_record
        self._entry: AuditEntry | None = None
        self._store_failed = False

    @property
    def entry(self) -> AuditEntry | None:
        """The recorded entry, if the pipeline already recorded one."""
        return self._entry

    def append(self, entry: AuditEntry) -> None:
        """Persist the single audit entry for this request."""
        if self._entry is not None:
            raise RuntimeError("chat call already has an audit entry")
        try:
            self._store.append(entry)
        except Exception:
            self._store_failed = True
            raise
        self._entry = entry
        if self._on_record is not None:
            self._on_record()

    def entries_for_key(self, end_user_id: str | None = None) -> list[AuditEntry]:
        """Delegate reads for interface completeness (not used by chat)."""
        return self._store.entries_for_key(end_user_id)

    def ensure_recorded(self, exc: BaseException | None = None) -> None:
        """Record a safe fallback outcome if no pipeline row exists."""
        if self._entry is not None or self._store_failed:
            return
        status = "failed"
        reason_code = "internal_error"
        if exc is None:
            reason_code = "unrecorded_call"
        elif isinstance(exc, RequestValidationError):
            status = "blocked"
            reason_code = "invalid_request"
        elif isinstance(exc, HTTPException):
            if exc.status_code < 500:
                status = "blocked"
                reason_code = "request_rejected"
            else:
                status = "failed"
                reason_code = "internal_error"
        self.append(
            _fallback_entry(
                owner_user_id=self._owner_user_id,
                api_key_id=self._api_key_id,
                provider=self._fallback_provider,
                model=self._fallback_model,
                status=status,
                reason_code=reason_code,
            )
        )


def _fallback_entry(
    *,
    owner_user_id: uuid.UUID,
    api_key_id: uuid.UUID,
    provider: str,
    model: str,
    status: str,
    reason_code: str,
) -> AuditEntry:
    """Build a safe entry with no caller-supplied context fields."""
    return AuditEntry(
        owner_user_id=owner_user_id,
        api_key_id=api_key_id,
        end_user_id=None,
        purpose=None,
        consent_ref=None,
        provider=provider,
        model=model,
        pii_counts=(),
        status=status,
        timestamp=datetime.now(timezone.utc),
        reason_code=reason_code,
    )


def _settings_for(request: Request) -> Settings:
    override = request.app.dependency_overrides.get(get_settings)
    return cast(Settings, override()) if override else get_settings()


def _session_for(request: Request) -> Generator[Session, None, None]:
    dependency = request.app.dependency_overrides.get(get_db) or get_db
    return cast(Generator[Session, None, None], dependency())


def record_rejected_request(request: Request) -> None:
    """Record a blocked row for a malformed chat request rejected before dependencies run.

    Malformed JSON is rejected before FastAPI solves dependencies, so the
    request-scoped recorder never starts. Authenticate the key independently
    and record a blocked row without looking at the rejected body.
    """
    if request.url.path not in _CHAT_PATHS:
        return
    if getattr(request.state, "chat_audit_recorder", None) is not None:
        # The request-scoped recorder handles schema validation in its cleanup.
        return

    authorization = request.headers.get("authorization")
    if not authorization:
        return
    scheme, _, token = authorization.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return

    session_generator: Generator[Session, None, None] | None = None
    try:
        settings = _settings_for(request)
        session_generator = _session_for(request)
        session = next(session_generator)
        key_store = build_api_key_store(settings, session)
        api_key_id = key_store.authenticate(token)
        if api_key_id is None:
            return
        owner_user_id = key_store.get_user_id(api_key_id)
        if owner_user_id is None:
            return

        provider, model = configured_llm_target(settings)
        build_audit_log(settings, session, api_key_id, owner_user_id).append(
            _fallback_entry(
                owner_user_id=owner_user_id,
                api_key_id=api_key_id,
                provider=provider,
                model=model,
                status="blocked",
                reason_code="invalid_request",
            )
        )
    except Exception as exc:  # noqa: BLE001 - never break validation response
        log_event(
            "audit_rejection_failed",
            level=logging.ERROR,
            errorType=type(exc).__name__,
        )
    finally:
        if session_generator is not None:
            session_generator.close()
