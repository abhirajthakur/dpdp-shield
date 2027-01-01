"""API tests for scoped end-user erasure and audit visibility."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.api.app import create_app
from dpdp_shield.api.deps import get_erasure_stores, get_llm_client
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import get_db
from dpdp_shield.domain.models import ErasureReceipt
from dpdp_shield.domain.ports import ErasureStore


def _auth(raw_api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw_api_key}"}


@pytest.fixture
def api_client(
    db_session: Session,
) -> Iterator[TestClient]:
    settings = get_settings().model_copy(
        update={
            "llm_provider": "fake",
            "allowed_purposes": ["chat", "support", "kyc_update"],
        }
    )
    app = create_app()
    fake_llm = FakeLLM(response="Done.")

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_llm_client] = lambda: fake_llm

    with TestClient(app) as client:
        yield client


def _chat(api_client: TestClient, raw_api_key: str, end_user_id: str) -> None:
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": end_user_id,
            "purpose": "support",
            "consentRef": f"consent-{end_user_id}",
            "message": "hello",
        },
    )
    assert response.status_code == 200


def _create_owner_with_key(
    db_session: Session,
    api_key_store,
    label: str,
) -> tuple[uuid.UUID, uuid.UUID, str]:
    uid = uuid.uuid4()
    db_session.add(
        UserRow(
            id=uid,
            email=f"{label}-{uid}@example.com",
            password_hash="fake-hash",
        )
    )
    db_session.commit()
    key_id, raw_key = api_key_store.create_key(uid, f"{label}-key")
    return uid, key_id, raw_key


def test_erasure_hides_only_target_end_users_earlier_rows(
    api_client: TestClient,
    raw_api_key: str,
    db_session: Session,
):
    _chat(api_client, raw_api_key, "user_001")
    _chat(api_client, raw_api_key, "user_002")

    response = api_client.delete(
        "/api/end-users/user_001",
        headers=_auth(raw_api_key),
    )

    assert response.status_code == 200
    receipt = response.json()
    assert receipt["failed"] == []
    assert receipt["retained"]
    assert receipt["retained"][0]["what"]
    assert receipt["retained"][0]["why"]
    assert receipt["retained"][0]["untilWhen"]
    assert receipt["deleted"]

    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    user_001_rows = [row for row in rows if row["endUserId"] == "user_001"]
    assert len(user_001_rows) == 1
    assert user_001_rows[0]["status"] == "erased"
    assert user_001_rows[0]["reasonCode"] == "erasure"

    user_002_rows = [row for row in rows if row["endUserId"] == "user_002"]
    assert len(user_002_rows) == 1
    assert user_002_rows[0]["status"] == "sent"

    filtered = api_client.get(
        "/api/audit",
        params={"endUserId": "user_001"},
        headers=_auth(raw_api_key),
    ).json()
    assert [row["status"] for row in filtered] == ["erased"]

    # Rows are retained physically; erasure only adds a marker row.
    db_count = db_session.execute(
        text("SELECT count(*) FROM audit_log WHERE end_user_id = 'user_001'")
    ).scalar()
    assert db_count == 2


def test_erasure_keeps_rows_without_end_user_id_visible(
    api_client: TestClient,
    raw_api_key: str,
):
    blocked = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user_001",
            "purpose": "unknown-purpose",
            "consentRef": "consent_001",
            "message": "hello",
        },
    )
    assert blocked.status_code == 400
    _chat(api_client, raw_api_key, "user_001")

    response = api_client.delete("/api/end-users/user_001", headers=_auth(raw_api_key))
    assert response.status_code == 200

    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert [(row["status"], row["endUserId"]) for row in rows] == [
        ("erased", "user_001"),
        ("blocked", None),
    ]


def test_new_calls_after_erasure_are_visible(
    api_client: TestClient,
    raw_api_key: str,
):
    _chat(api_client, raw_api_key, "user_001")
    assert (
        api_client.delete("/api/end-users/user_001", headers=_auth(raw_api_key)).status_code
        == 200
    )
    _chat(api_client, raw_api_key, "user_001")

    rows = api_client.get(
        "/api/audit",
        params={"endUserId": "user_001"},
        headers=_auth(raw_api_key),
    ).json()
    assert [row["status"] for row in rows] == ["sent", "erased"]


def test_another_owners_erase_call_changes_nothing(
    api_client: TestClient,
    db_session: Session,
    api_key_store,
):
    _, _, raw_a = _create_owner_with_key(db_session, api_key_store, "owner-a")
    _, _, raw_b = _create_owner_with_key(db_session, api_key_store, "owner-b")
    _chat(api_client, raw_a, "user_001")
    _chat(api_client, raw_b, "user_001")

    response = api_client.delete("/api/end-users/user_001", headers=_auth(raw_b))
    assert response.status_code == 200

    owner_a_rows = api_client.get("/api/audit", headers=_auth(raw_a)).json()
    assert len(owner_a_rows) == 1
    assert owner_a_rows[0]["endUserId"] == "user_001"
    assert owner_a_rows[0]["status"] == "sent"

    owner_b_rows = api_client.get("/api/audit", headers=_auth(raw_b)).json()
    assert [row["status"] for row in owner_b_rows] == ["erased"]


def test_erasure_store_failure_is_reported_in_receipt(
    api_client: TestClient,
    raw_api_key: str,
):
    class FailingStore(ErasureStore):
        def erase(self, end_user_id: str) -> ErasureReceipt:
            raise RuntimeError(f"sensitive detail for {end_user_id}")

    api_client.app.dependency_overrides[get_erasure_stores] = lambda: [FailingStore()]

    response = api_client.delete("/api/end-users/user_001", headers=_auth(raw_api_key))

    assert response.status_code == 200
    receipt = response.json()
    assert receipt["deleted"] == []
    assert receipt["retained"] == []
    assert receipt["failed"] == ["FailingStore: erasure failed"]
    assert "sensitive detail" not in response.text
    assert "user_001" not in response.text


def test_erasure_requires_valid_api_key(
    api_client: TestClient,
    db_session: Session,
):
    assert api_client.delete("/api/end-users/user_001").status_code == 401
    assert (
        api_client.delete(
            "/api/end-users/user_001",
            headers=_auth("dpk_not-a-valid-key"),
        ).status_code
        == 401
    )
    count = db_session.execute(text("SELECT count(*) FROM audit_log")).scalar()
    assert count == 0


def test_erasure_rejects_pii_in_end_user_id(
    api_client: TestClient,
    raw_api_key: str,
    db_session: Session,
):
    response = api_client.delete(
        "/api/end-users/user_aadhar_123456789012",
        headers=_auth(raw_api_key),
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error"]["code"] == "pii_in_end_user_id"
    count = db_session.execute(text("SELECT count(*) FROM audit_log")).scalar()
    assert count == 0


def test_removed_user_data_routes_are_gone(
    api_client: TestClient,
    raw_api_key: str,
):
    assert api_client.get("/api/users", headers=_auth(raw_api_key)).status_code == 404
    assert (
        api_client.get(
            "/api/users/user_001/data",
            headers=_auth(raw_api_key),
        ).status_code
        == 404
    )
    assert (
        api_client.delete(
            "/api/users/user_001",
            headers=_auth(raw_api_key),
        ).status_code
        == 404
    )
