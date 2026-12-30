"""Tests for user signup/signin/me and API key authentication."""

from __future__ import annotations

import base64
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from dpdp_shield.api.app import create_app
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import get_db


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """A test client whose routes use the test session and fake LLM."""
    settings = get_settings().model_copy(
        update={
            "llm_provider": "fake",
        }
    )
    app = create_app()

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as test_client:
        yield test_client


def _basic_auth(email: str, password: str) -> dict[str, str]:
    """Create a Basic auth header."""
    token = base64.b64encode(f"{email}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def _bearer_auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _error_code(response) -> str:
    return response.json()["detail"]["error"]["code"]


def test_signup_and_signin(client: TestClient) -> None:
    """Signup creates a user, signin verifies credentials."""
    # Signup
    resp = client.post(
        "/api/users/signup",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "alice@example.com"
    assert "userId" in body

    # Signup again with same email → error
    resp = client.post(
        "/api/users/signup",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert resp.status_code == 400

    # Signin with correct credentials
    resp = client.post(
        "/api/users/signin",
        json={"email": "alice@example.com", "password": "secret123"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["email"] == "alice@example.com"

    # Signin with wrong password
    resp = client.post(
        "/api/users/signin",
        json={"email": "alice@example.com", "password": "wrong"},
    )
    assert resp.status_code == 400

    # Signin with unknown email
    resp = client.post(
        "/api/users/signin",
        json={"email": "nope@example.com", "password": "secret123"},
    )
    assert resp.status_code == 400


def test_me_endpoint(client: TestClient, user_id: str, session_token: str) -> None:
    """GET /users/me requires Bearer session token."""
    # No auth → 401
    resp = client.get("/api/users/me")
    assert resp.status_code == 401

    # Valid Bearer token
    resp = client.get(
        "/api/users/me",
        headers=_bearer_auth(session_token),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["userId"] == user_id

    # Wrong token → 401
    resp = client.get(
        "/api/users/me",
        headers=_bearer_auth("wrong-token"),
    )
    assert resp.status_code == 401


def test_api_keys_are_hashed_at_rest(api_key_store, test_engine, user_id) -> None:
    """Only a hash of a high-entropy API key is stored."""
    import uuid

    uid = uuid.UUID(user_id)
    api_key_id, raw_key = api_key_store.create_key(uid, "test-app")

    assert len(raw_key) >= 32
    assert raw_key.startswith("dpk_")
    authenticated_id = api_key_store.authenticate(raw_key)
    assert authenticated_id == api_key_id
    assert api_key_store.authenticate("wrong-key") is None

    with test_engine.connect() as conn:
        row = conn.execute(
            text("SELECT id, user_id, name, api_key_hash, created_at, revoked_at FROM api_keys")
        ).one()

    assert str(row.id) == str(api_key_id)
    assert str(row.user_id) == str(user_id)
    assert row.name == "test-app"
    assert row.api_key_hash != raw_key
    assert raw_key not in row.api_key_hash
    assert len(row.api_key_hash) == 64
    assert row.revoked_at is None


def test_revoked_key_is_rejected(api_key_store, user_id) -> None:
    """A revoked key cannot authenticate."""
    import uuid

    uid = uuid.UUID(user_id)
    api_key_id, raw_key = api_key_store.create_key(uid, "to-be-revoked")

    # Key works before revocation
    authenticated_id = api_key_store.authenticate(raw_key)
    assert authenticated_id == api_key_id

    # Revoke the key
    api_key_store.revoke_key(api_key_id, uid)

    # Key fails after revocation
    assert api_key_store.authenticate(raw_key) is None


def test_same_name_keys_have_separate_scopes(api_key_store, user_id) -> None:
    """Two keys with the same name are independent scopes."""
    import uuid

    uid = uuid.UUID(user_id)
    id_a, _ = api_key_store.create_key(uid, "support-app")
    id_b, _ = api_key_store.create_key(uid, "support-app")

    assert id_a != id_b


def test_chat_route_requires_api_key(client: TestClient) -> None:
    """Chat requires a valid API key."""
    unauthenticated = client.post(
        "/api/chat",
        json={
            "userId": "user-a",
            "message": "bhai mera aadhar no 1234 5678 9012 hai",
            "purpose": "account update",
            "consentRef": "consent-123",
        },
    )
    assert unauthenticated.status_code == 401


def test_api_key_routes_require_session(client: TestClient) -> None:
    """API key management requires Bearer session token."""
    # No auth → 401
    resp = client.get("/api/api-keys")
    assert resp.status_code == 401

    resp = client.post(
        "/api/api-keys",
        json={"name": "my-key"},
    )
    assert resp.status_code == 401

    resp = client.delete("/api/api-keys/some-key-id")
    assert resp.status_code == 401
