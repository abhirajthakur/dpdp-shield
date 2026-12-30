"""Tests for the database session dependency and API dependency wiring."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from dpdp_shield.api.app import create_app
from dpdp_shield.core import database
from dpdp_shield.core.database import get_db
from dpdp_shield.domain.models import AuditEntry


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
            "(api_key_id, user_id, purpose, consent_ref, masked_text, tokens_count, "
            "timestamp, decision) "
            "VALUES (:api_key_id, 'user-a', 'kyc', 'c-1', 'masked', 0, "
            "'2026-12-24T10:00:00+00:00', 'allow')"
        ),
        {"api_key_id": str(api_key_id)},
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

    audit_log = PostgresAuditLog(db_session, api_key_id)
    audit_log.append(
        AuditEntry(
            api_key_id=api_key_id,
            user_id="user-a",
            purpose="kyc",
            consent_ref="consent-1",
            masked_text="<AADHAAR_1> verified",
            tokens_count=1,
            timestamp="2026-12-24T10:00:00+00:00",
            decision="allow",
            reason="",
        )
    )

    app = create_app()

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.get(
            "/api/audit",
            params={"userId": "user-a"},
            headers={"Authorization": f"Bearer {raw_key}"},
        )

    assert response.status_code == 200
    assert response.json() == [
        {
            "userId": "user-a",
            "purpose": "kyc",
            "consentRef": "consent-1",
            "maskedText": "<AADHAAR_1> verified",
            "tokensCount": 1,
            "timestamp": "2026-12-24T10:00:00+00:00",
            "decision": "allow",
            "reason": "",
        }
    ]
