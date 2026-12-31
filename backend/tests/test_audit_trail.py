"""End-to-end audit trail and JSON app log tests."""

from __future__ import annotations

import io
import json
import logging
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.api.app import create_app
from dpdp_shield.api.deps import get_llm_client
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import get_db
from dpdp_shield.core.logging import JsonFormatter


def _auth(raw_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw_key}"}


def _chat_headers(
    raw_key: str,
    *,
    end_user_id: str = "user_001",
    purpose: str = "support",
    consent_ref: str = "consent_001",
) -> dict[str, str]:
    return {
        **_auth(raw_key),
        "X-End-User-Id": end_user_id,
        "X-Purpose": purpose,
        "X-Consent-Ref": consent_ref,
    }


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("dpdp_shield")
    logger.addHandler(handler)
    try:
        yield stream
    finally:
        logger.removeHandler(handler)


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM(response="Done.")


@pytest.fixture
def api_client(
    db_session: Session,
    fake_llm: FakeLLM,
) -> Iterator[TestClient]:
    settings = get_settings().model_copy(
        update={
            "llm_provider": "fake",
            "allowed_purposes": ["chat", "support", "kyc_update"],
        }
    )
    app = create_app()

    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_llm_client] = lambda: fake_llm

    with TestClient(app) as client:
        yield client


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


def _log_lines(stream: io.StringIO) -> list[dict]:
    stream.seek(0)
    return [json.loads(line) for line in stream.read().splitlines() if line.strip()]


def _all_db_text(db_session: Session) -> str:
    rows: list[str] = []
    for table in ("users", "api_keys", "audit_log"):
        values = db_session.scalars(
            text(f'SELECT row_to_json("{table}")::text FROM "{table}"')
        ).all()
        rows.extend(str(value) for value in values)
    return "\n".join(rows)


def test_sent_call_has_no_message_text_in_db_or_logs(
    api_client: TestClient,
    raw_api_key: str,
    db_session: Session,
    logs: io.StringIO,
):
    message = "private-message-marker-xyz mera aadhar 1234 5678 9012 hai"
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user_001",
            "purpose": "support",
            "consentRef": "consent_001",
            "message": message,
        },
    )

    assert response.status_code == 200
    request_id = response.headers["X-Request-ID"]
    body = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(body) == 1
    assert body[0]["status"] == "sent"
    assert body[0]["piiCounts"] == {"aadhaar": 1}
    assert body[0]["provider"] == "fake"
    assert body[0]["model"] == "fake"
    assert body[0]["endUserId"] == "user_001"
    assert "maskedText" not in body[0]

    db_text = _all_db_text(db_session)
    for secret in ("1234 5678 9012", "private-message-marker-xyz", "mera aadhar"):
        assert secret not in db_text

    log_text = logs.getvalue()
    for secret in ("1234 5678 9012", "private-message-marker-xyz", "mera aadhar"):
        assert secret not in log_text

    events = _log_lines(logs)
    completed = [event for event in events if event["event"] == "request_completed"]
    assert completed
    assert completed[0]["requestId"] == request_id
    assert completed[0]["path"] == "/api/chat"
    assert completed[0]["statusCode"] == 200
    assert isinstance(completed[0]["durationMs"], (int, float))
    pipeline = [event for event in events if event["event"] == "chat_pipeline"]
    assert pipeline[-1]["status"] == "sent"
    assert "maskMs" in pipeline[-1]
    assert "llmMs" in pipeline[-1]
    assert "restoreMs" in pipeline[-1]


def test_blocked_call_records_row_without_rejected_value(
    api_client: TestClient,
    raw_api_key: str,
    db_session: Session,
    logs: io.StringIO,
):
    rejected_purpose = "marketing-secret-marker-xyz"
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user-secret-marker",
            "purpose": rejected_purpose,
            "consentRef": "consent-secret-marker",
            "message": "message-secret-marker",
        },
    )

    assert response.status_code == 400
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "blocked"
    assert rows[0]["reasonCode"] == "unknown_purpose"
    assert rows[0]["purpose"] is None
    assert rows[0]["endUserId"] is None
    assert rows[0]["consentRef"] is None
    assert rows[0]["piiCounts"] == {}

    for secret in (
        rejected_purpose,
        "user-secret-marker",
        "consent-secret-marker",
        "message-secret-marker",
    ):
        assert secret not in _all_db_text(db_session)
        assert secret not in logs.getvalue()


def test_schema_rejection_records_blocked_row_and_does_not_echo_value(
    api_client: TestClient,
    raw_api_key: str,
    logs: io.StringIO,
):
    marker = "schema-secret-marker-xyz"
    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json={"model": "test", "messages": marker},
    )

    assert response.status_code == 422
    assert marker not in response.text
    assert response.json()["detail"]["error"]["code"] == "invalid_request"
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "blocked"
    assert rows[0]["reasonCode"] == "invalid_request"
    assert marker not in logs.getvalue()


def test_malformed_json_records_blocked_row_without_body_text(
    api_client: TestClient,
    raw_api_key: str,
    logs: io.StringIO,
):
    marker = "malformed-secret-marker-xyz"
    response = api_client.post(
        "/v1/chat/completions",
        headers={**_chat_headers(raw_api_key), "Content-Type": "application/json"},
        content=f'{{"model": "test", "messages": "{marker}"',
    )

    assert response.status_code == 422
    assert marker not in response.text
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "blocked"
    assert rows[0]["reasonCode"] == "invalid_request"
    assert marker not in logs.getvalue()


def test_completions_audit_records_actual_provider_and_model(
    api_client: TestClient,
    raw_api_key: str,
):
    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json={
            "model": "requested-model-not-used-by-adapter",
            "messages": [{"role": "user", "content": "hello"}],
        },
    )

    assert response.status_code == 200
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["provider"] == "fake"
    assert rows[0]["model"] == "fake"
    assert rows[0]["status"] == "sent"


def test_invalid_key_rejection_records_no_audit_row(
    api_client: TestClient,
    db_session: Session,
):
    response = api_client.post(
        "/api/chat",
        headers=_auth("dpk_not-a-valid-key"),
        json={
            "endUserId": "user_001",
            "purpose": "support",
            "consentRef": "consent_001",
            "message": "hello",
        },
    )

    assert response.status_code == 401
    count = db_session.execute(text("SELECT count(*) FROM audit_log")).scalar()
    assert count == 0


def test_failed_llm_call_records_failed_row_without_exception_text(
    api_client: TestClient,
    raw_api_key: str,
    logs: io.StringIO,
):
    class RaisingLLM(FakeLLM):
        def generate(self, prompt: str, **kwargs) -> str:
            raise RuntimeError("provider-secret-marker-xyz 1234 5678 9012")

    api_client.app.dependency_overrides[get_llm_client] = lambda: RaisingLLM()
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user_001",
            "purpose": "support",
            "consentRef": "consent_001",
            "message": "mera aadhar 1234 5678 9012 hai",
        },
    )

    assert response.status_code == 502
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["reasonCode"] == "llm_error"
    assert rows[0]["piiCounts"] == {"aadhaar": 1}
    assert rows[0]["endUserId"] == "user_001"
    assert "provider-secret-marker-xyz" not in response.text
    assert "provider-secret-marker-xyz" not in logs.getvalue()


def test_audit_is_newest_first_and_isolated_by_key_and_owner(
    api_client: TestClient,
    db_session: Session,
    api_key_store,
):
    _, _key_a1, raw_a1 = _create_owner_with_key(db_session, api_key_store, "owner-a1")
    _, _key_a2, raw_a2 = _create_owner_with_key(db_session, api_key_store, "owner-a2")
    _, _key_b, raw_b = _create_owner_with_key(db_session, api_key_store, "owner-b")

    for end_user in ("user-a", "user-b"):
        response = api_client.post(
            "/api/chat",
            headers=_auth(raw_a1),
            json={
                "endUserId": end_user,
                "purpose": "support",
                "consentRef": f"consent-{end_user}",
                "message": "hello",
            },
        )
        assert response.status_code == 200

    rows = api_client.get("/api/audit", headers=_auth(raw_a1)).json()
    assert [row["endUserId"] for row in rows] == ["user-b", "user-a"]
    filtered = api_client.get(
        "/api/audit",
        params={"endUserId": "user-a"},
        headers=_auth(raw_a1),
    ).json()
    assert [row["endUserId"] for row in filtered] == ["user-a"]

    # Existing isolation rule is per key, so even the same owner's second key
    # and another owner's key see no rows from key A1.
    assert api_client.get("/api/audit", headers=_auth(raw_a2)).json() == []
    assert api_client.get("/api/audit", headers=_auth(raw_b)).json() == []


def test_audit_rows_cannot_be_updated_or_deleted(
    api_client: TestClient,
    raw_api_key: str,
    db_session: Session,
):
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user_001",
            "purpose": "support",
            "consentRef": "consent_001",
            "message": "hello",
        },
    )
    assert response.status_code == 200

    with pytest.raises(Exception, match="append-only"):
        db_session.execute(text("UPDATE audit_log SET purpose = 'changed'"))
    db_session.rollback()

    with pytest.raises(Exception, match="append-only"):
        db_session.execute(text("DELETE FROM audit_log"))
    db_session.rollback()

    rows = db_session.execute(text("SELECT purpose FROM audit_log")).scalars().all()
    assert rows == ["support"]
