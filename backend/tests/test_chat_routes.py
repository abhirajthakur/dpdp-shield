"""API tests for chat request fields on /api/chat and /v1/chat/completions."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.api.app import create_app
from dpdp_shield.api.deps import get_llm_client
from dpdp_shield.core.config import get_settings
from dpdp_shield.core.database import get_db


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


def _auth(raw_api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw_api_key}"}


def _chat_headers(
    raw_api_key: str,
    *,
    end_user_id: str = "user_001",
    purpose: str = "support",
    consent_ref: str = "consent_001",
) -> dict[str, str]:
    return {
        **_auth(raw_api_key),
        "X-End-User-Id": end_user_id,
        "X-Purpose": purpose,
        "X-Consent-Ref": consent_ref,
    }


def _completions_body() -> dict:
    return {
        "model": "openai/gpt-oss-20b",
        "messages": [
            {"role": "system", "content": "You are a bank support assistant."},
            {"role": "user", "content": "mera aadhar 1234 5678 9012 hai"},
        ],
    }


def test_chat_valid_request(api_client: TestClient, raw_api_key: str, fake_llm: FakeLLM):
    """Valid /api/chat request masks PII before the LLM."""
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

    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "allow"
    assert body["tokensCount"] == 1
    assert len(fake_llm.calls) == 1
    assert "1234 5678 9012" not in fake_llm.calls[0]
    assert "<AADHAAR_1>" in fake_llm.calls[0]


@pytest.mark.parametrize(
    "payload",
    [
        {"purpose": "support", "consentRef": "consent_001", "message": "hi"},
        {"endUserId": "user_001", "consentRef": "consent_001", "message": "hi"},
        {"endUserId": "user_001", "purpose": "support", "message": "hi"},
        {
            "endUserId": "user_001",
            "purpose": "   ",
            "consentRef": "consent_001",
            "message": "hi",
        },
        {
            "endUserId": "user_001",
            "purpose": "support",
            "consentRef": "   ",
            "message": "hi",
        },
    ],
)
def test_chat_missing_field_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
    payload: dict,
):
    """Missing or blank context fields return 400 without calling the LLM."""
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json=payload,
    )

    assert response.status_code == 400
    assert fake_llm.calls == []


def test_chat_unknown_purpose_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
):
    """Purpose not in settings.allowed_purposes returns 400."""
    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json={
            "endUserId": "user_001",
            "purpose": "marketing",
            "consentRef": "consent_001",
            "message": "hello",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error"]["code"] == "unknown_purpose"
    assert fake_llm.calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("endUserId", "user_aadhar_123456789012"),
        ("consentRef", "consent_aadhar_123456789012"),
    ],
)
def test_chat_pii_in_id_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
    field: str,
    value: str,
):
    """PII in end user ID or consent reference returns 400 without calling LLM."""
    payload = {
        "endUserId": "user_001",
        "purpose": "support",
        "consentRef": "consent_001",
        "message": "hello",
    }
    payload[field] = value

    response = api_client.post(
        "/api/chat",
        headers=_auth(raw_api_key),
        json=payload,
    )

    assert response.status_code == 400
    assert fake_llm.calls == []


def test_completions_valid_conversation(
    api_client: TestClient,
    raw_api_key: str,
):
    """OpenAI-compatible route masks the full conversation and restores reply."""
    llm = FakeLLM(response="Aadhaar <AADHAAR_1> verified.")
    api_client.app.dependency_overrides[get_llm_client] = lambda: llm

    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json=_completions_body(),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["object"] == "chat.completion"
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert body["choices"][0]["message"]["content"] == "Aadhaar 1234 5678 9012 verified."

    assert len(llm.calls) == 1
    sent = llm.calls[0]
    assert "You are a bank support assistant." in sent
    assert "1234 5678 9012" not in sent
    assert "<AADHAAR_1>" in sent


@pytest.mark.parametrize(
    "missing_header",
    ["X-End-User-Id", "X-Purpose", "X-Consent-Ref"],
)
def test_completions_missing_header_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
    missing_header: str,
):
    """Missing required context header returns 400 without calling the LLM."""
    headers = _chat_headers(raw_api_key)
    del headers[missing_header]

    response = api_client.post(
        "/v1/chat/completions",
        headers=headers,
        json=_completions_body(),
    )

    assert response.status_code == 400
    assert fake_llm.calls == []


def test_completions_unknown_purpose_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
):
    """Header purpose not in settings returns 400."""
    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key, purpose="marketing"),
        json=_completions_body(),
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error"]["code"] == "unknown_purpose"
    assert fake_llm.calls == []


@pytest.mark.parametrize(
    "header_name",
    ["X-End-User-Id", "X-Consent-Ref"],
)
def test_completions_pii_in_header_returns_400(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
    header_name: str,
):
    """PII in end user ID or consent header returns 400 without calling LLM."""
    headers = _chat_headers(raw_api_key)
    headers[header_name] = "value_aadhar_123456789012"

    response = api_client.post(
        "/v1/chat/completions",
        headers=headers,
        json=_completions_body(),
    )

    assert response.status_code == 400
    assert fake_llm.calls == []


def test_completions_requires_api_key(api_client: TestClient, fake_llm: FakeLLM):
    """OpenAI-compatible route still requires a dpk_ API key."""
    headers = _chat_headers("not-a-key")
    response = api_client.post(
        "/v1/chat/completions",
        headers=headers,
        json=_completions_body(),
    )

    assert response.status_code == 401
    assert fake_llm.calls == []
