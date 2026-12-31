"""Tests for the database session dependency and API dependency wiring."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from dpdp_shield.api.app import create_app
from dpdp_shield.core import database
from dpdp_shield.core.database import get_db
from dpdp_shield.domain.models import AuditEntry, PiiCount


def test_get_db_yields_session_and_closes_it(test_engine, monkeypatch):
    """get_db yields a usable session and closes it after the request."""
    session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )
    monkeypatch.setattr(database, "SessionLocal", session_factory)

    generator = get_db()
    session = next(generator)

    assert isinstance(session, Session)
    session.execute(text("SELECT 1"))
    assert session.in_transaction()

    with pytest.raises(StopIteration):
        next(generator)

    assert not session.in_transaction()


def test_get_db_rolls_back_on_error(db_session, test_engine, monkeypatch, api_key_store, user_id):
    """get_db rolls back an open transaction when the request raises."""
    import uuid

    uid = uuid.UUID(user_id)
    api_key_id, _raw_key = api_key_store.create_key(uid, "test-app")

    session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )
    monkeypatch.setattr(database, "SessionLocal", session_factory)

    generator = get_db()
    session = next(generator)
    session.execute(
        text(
            "INSERT INTO audit_log "
            "(owner_user_id, api_key_id, end_user_id, purpose, consent_ref, provider, "
            "model, pii_counts, status, reason_code, timestamp) "
            "VALUES (:owner_user_id, :api_key_id, 'user-a', 'kyc', 'c-1', 'fake', "
            "'fake', '{}'::jsonb, 'sent', '', '2026-12-24T10:00:00+00:00')"
        ),
        {"owner_user_id": user_id, "api_key_id": str(api_key_id)},
    )

    with pytest.raises(RuntimeError, match="boom"):
        generator.throw(RuntimeError("boom"))

    with test_engine.connect() as conn:
        count = conn.scalar(text("SELECT count(*) FROM audit_log"))
    assert count == 0


def test_audit_route_uses_injected_db_session(
    db_session, api_key_store, user_id
):
    """FastAPI can override get_db so routes use the test session."""
    import uuid

    from dpdp_shield.adapters.stores.audit import PostgresAuditLog

    uid = uuid.UUID(user_id)
    api_key_id, raw_key = api_key_store.create_key(uid, "test-app")

    audit_log = PostgresAuditLog(db_session, api_key_id, uid)
    audit_log.append(
        AuditEntry(
            owner_user_id=uid,
            api_key_id=api_key_id,
            end_user_id="user-a",
            purpose="kyc",
            consent_ref="consent-1",
            provider="groq",
            model="openai/gpt-oss-20b",
            pii_counts=(PiiCount(kind="aadhaar", count=1),),
            status="sent",
            timestamp=datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc),
            reason_code="",
        )
    )

    app = create_app()

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.get(
            "/api/audit",
            headers={"Authorization": f"Bearer {raw_key}"},
        )

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["endUserId"] == "user-a"
    assert body[0]["purpose"] == "kyc"
    assert body[0]["consentRef"] == "consent-1"
    assert body[0]["piiCounts"] == {"aadhaar": 1}
    assert body[0]["status"] == "sent"
    assert body[0]["provider"] == "groq"
    assert "maskedText" not in body[0]
    assert "masked_text" not in body[0]
