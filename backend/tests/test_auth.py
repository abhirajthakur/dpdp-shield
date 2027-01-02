"""Tests for email/password auth, session cookies and API key auth."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from dpdp_shield.adapters.security.passwords import Argon2PasswordHasher
from dpdp_shield.adapters.stores.models.sessions import Session as SessionRow
from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.api.app import create_app
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import get_db

ALLOWED_ORIGIN = "http://localhost:5173"


@contextmanager
def _client(db_session: Session, **overrides) -> Iterator[TestClient]:
    settings = get_settings().model_copy(
        update={"llm_provider": "fake", **overrides}
    )
    app = create_app()

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    with _client(db_session) as test_client:
        yield test_client


def _signup(
    client: TestClient,
    email: str = "alice@example.com",
    password: str = "correct horse battery staple",
):
    return client.post(
        "/auth/signup",
        json={"email": email, "password": password},
    )


def _login(
    client: TestClient,
    email: str = "alice@example.com",
    password: str = "correct horse battery staple",
):
    return client.post(
        "/auth/login",
        json={"email": email, "password": password},
    )


def test_signup_creates_argon2id_hash_and_session_cookie(
    client: TestClient, db_session: Session
) -> None:
    response = _signup(client)

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"
    assert body["userId"]

    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "secure" not in cookie_header
    assert client.cookies.get("dpdp_session")

    row = db_session.scalar(
        select(UserRow).where(UserRow.email == "alice@example.com")
    )
    assert row is not None
    assert row.password_hash is not None
    assert row.password_hash.startswith("$argon2id$")
    assert "correct horse battery staple" not in row.password_hash
    assert Argon2PasswordHasher().verify(
        "correct horse battery staple", row.password_hash
    )

    session_row = db_session.scalar(select(SessionRow))
    assert session_row is not None
    assert len(session_row.token_hash) == 64
    raw_token = client.cookies.get("dpdp_session")
    assert raw_token is not None
    assert session_row.token_hash != raw_token
    assert raw_token not in session_row.token_hash


def test_password_hash_column_is_nullable(client: TestClient, db_session: Session) -> None:
    nullable = db_session.scalar(
        text(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name = 'users' AND column_name = 'password_hash'"
        )
    )
    assert nullable == "YES"

    user_id = uuid.uuid4()
    db_session.add(UserRow(id=user_id, email="oauth@example.com"))
    db_session.commit()
    row = db_session.get(UserRow, user_id)
    assert row is not None
    assert row.password_hash is None


def test_signup_cookie_is_secure_outside_local_development(
    db_session: Session,
) -> None:
    with _client(db_session, environment="production") as production_client:
        response = _signup(production_client, email="prod@example.com")

    assert response.status_code == 201
    assert "secure" in response.headers["set-cookie"].lower()


def test_duplicate_signup_is_rejected(client: TestClient) -> None:
    assert _signup(client).status_code == 201
    duplicate = _signup(client)
    assert duplicate.status_code == 400
    assert duplicate.json()["detail"]["error"]["code"] == "signup_error"


def test_login_sets_session_cookie_and_me_returns_user(client: TestClient) -> None:
    signup_response = _signup(client)
    assert signup_response.status_code == 201
    user_id = signup_response.json()["userId"]

    me = client.get("/auth/me")
    assert me.status_code == 200
    assert me.json() == {"userId": user_id, "email": "alice@example.com"}

    client.cookies.clear()
    assert client.get("/auth/me").status_code == 401

    login_response = _login(client)
    assert login_response.status_code == 200
    assert login_response.json()["userId"] == user_id
    assert client.get("/auth/me").status_code == 200


def test_wrong_email_and_wrong_password_return_same_response(
    client: TestClient, db_session: Session
) -> None:
    assert _signup(client).status_code == 201
    client.cookies.clear()
    sessions_before = db_session.scalar(select(func.count()).select_from(SessionRow))

    wrong_password = _login(client, password="wrong password")
    unknown_email = _login(client, email="nobody@example.com")

    assert wrong_password.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["detail"]["error"]["message"] == (
        "Invalid email or password"
    )
    sessions_after = db_session.scalar(select(func.count()).select_from(SessionRow))
    assert sessions_after == sessions_before


def test_login_rejects_malformed_stored_hash(client: TestClient, db_session: Session) -> None:
    user_id = uuid.uuid4()
    db_session.add(
        UserRow(
            id=user_id,
            email="broken@example.com",
            password_hash="not-an-argon2-hash",
        )
    )
    db_session.commit()

    response = _login(client, email="broken@example.com", password="anything")

    assert response.status_code == 401


def test_logout_ends_session_immediately(
    client: TestClient, db_session: Session
) -> None:
    response = _signup(client)
    assert response.status_code == 201
    token = client.cookies.get("dpdp_session")
    assert token is not None

    logout = client.post(
        "/auth/logout",
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert logout.status_code == 204

    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(SessionRow)) == 0

    # Even replaying the old cookie must fail immediately.
    replay = client.get(
        "/auth/me",
        headers={"Cookie": f"dpdp_session={token}"},
    )
    assert replay.status_code == 401


def test_logout_requires_trusted_origin(client: TestClient) -> None:
    assert _signup(client).status_code == 201

    rejected = client.post(
        "/auth/logout",
        headers={"Origin": "https://evil.example"},
    )
    assert rejected.status_code == 403

    assert client.get("/auth/me").status_code == 200


def test_idle_and_max_lifetime_sessions_return_401(
    client: TestClient, db_session: Session
) -> None:
    assert _signup(client).status_code == 201
    now = datetime.now(timezone.utc)
    db_session.execute(
        update(SessionRow).values(
            last_seen_at=now - timedelta(minutes=61),
        )
    )
    db_session.commit()

    idle_response = client.get("/auth/me")
    assert idle_response.status_code == 401
    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(SessionRow)) == 0

    client.cookies.clear()
    assert _login(client).status_code == 200
    db_session.execute(
        update(SessionRow).values(expires_at=now - timedelta(seconds=1))
    )
    db_session.commit()

    expired_response = client.get("/auth/me")
    assert expired_response.status_code == 401


def test_valid_request_touches_last_seen_at(
    client: TestClient, db_session: Session
) -> None:
    assert _signup(client).status_code == 201
    old_seen = datetime.now(timezone.utc) - timedelta(minutes=30)
    db_session.execute(update(SessionRow).values(last_seen_at=old_seen))
    db_session.commit()

    assert client.get("/auth/me").status_code == 200
    db_session.expire_all()
    new_seen = db_session.scalar(select(SessionRow.last_seen_at))
    assert new_seen is not None
    assert new_seen > old_seen


def test_login_and_signup_rate_limits(db_session: Session) -> None:
    with _client(
        db_session,
        auth_signup_rate_limit=1,
        auth_login_rate_limit=2,
        auth_rate_limit_window_seconds=60,
    ) as limited_client:
        assert _signup(limited_client, email="one@example.com").status_code == 201
        second_signup = _signup(limited_client, email="two@example.com")
        assert second_signup.status_code == 429
        assert second_signup.json()["detail"]["error"]["code"] == "rate_limited"
        assert int(second_signup.headers["retry-after"]) >= 1

        assert _login(limited_client, email="one@example.com", password="bad").status_code == 401
        assert _login(limited_client, email="one@example.com", password="bad").status_code == 401
        limited = _login(limited_client, email="one@example.com", password="bad")
        assert limited.status_code == 429
        assert int(limited.headers["retry-after"]) >= 1


def test_api_key_management_uses_session_cookie_and_origin(
    client: TestClient,
) -> None:
    assert client.get("/api/api-keys").status_code == 401
    assert _signup(client).status_code == 201

    rejected = client.post(
        "/api/api-keys",
        json={"name": "blocked"},
        headers={"Origin": "https://evil.example"},
    )
    assert rejected.status_code == 403

    created = client.post(
        "/api/api-keys",
        json={"name": "support-app"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert created.status_code == 201
    key_id = created.json()["apiKeyId"]
    assert created.json()["apiKey"].startswith("dpk_")

    listed = client.get("/api/api-keys")
    assert listed.status_code == 200
    assert [key["apiKeyId"] for key in listed.json()["keys"]] == [key_id]

    rejected_delete = client.delete(
        f"/api/api-keys/{key_id}",
        headers={"Origin": "https://evil.example"},
    )
    assert rejected_delete.status_code == 403

    revoked = client.delete(
        f"/api/api-keys/{key_id}",
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert revoked.status_code == 204


def test_legacy_users_routes_are_removed(client: TestClient) -> None:
    assert client.post(
        "/api/users/signup",
        json={"email": "old@example.com", "password": "old-password"},
    ).status_code == 404
    assert client.post(
        "/api/users/signin",
        json={"email": "old@example.com", "password": "old-password"},
    ).status_code == 404
    assert client.get("/api/users/me").status_code == 404


def test_chat_and_api_key_routes_still_require_api_key(client: TestClient) -> None:
    unauthenticated = client.post(
        "/api/chat",
        json={
            "endUserId": "user-a",
            "message": "bhai mera aadhar no 1234 5678 9012 hai",
            "purpose": "support",
            "consentRef": "consent-123",
        },
    )
    assert unauthenticated.status_code == 401


def test_api_keys_are_hashed_at_rest(api_key_store, test_engine, user_id) -> None:
    """Only a hash of a high-entropy API key is stored."""
    uid = uuid.UUID(user_id)
    api_key_id, raw_key = api_key_store.create_key(uid, "test-app")

    assert len(raw_key) >= 32
    assert raw_key.startswith("dpk_")
    authenticated_id = api_key_store.authenticate(raw_key)
    assert authenticated_id == api_key_id
    assert api_key_store.authenticate("wrong-key") is None

    with test_engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, user_id, name, api_key_hash, created_at, revoked_at "
                "FROM api_keys"
            )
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
    uid = uuid.UUID(user_id)
    api_key_id, raw_key = api_key_store.create_key(uid, "to-be-revoked")

    assert api_key_store.authenticate(raw_key) == api_key_id

    api_key_store.revoke_key(api_key_id, uid)

    assert api_key_store.authenticate(raw_key) is None


def test_same_name_keys_have_separate_scopes(api_key_store, user_id) -> None:
    """Two keys with the same name are independent scopes."""
    uid = uuid.UUID(user_id)
    id_a, _ = api_key_store.create_key(uid, "support-app")
    id_b, _ = api_key_store.create_key(uid, "support-app")

    assert id_a != id_b
