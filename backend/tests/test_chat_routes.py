"""API tests for chat request fields on /api/chat and /v1/chat/completions."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.api.app import create_app
from dpdp_shield.api.deps import get_detector_list, get_llm_client
from dpdp_shield.api.routes.chat import BANK_SUPPORT_SYSTEM_PROMPT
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
    assert isinstance(body["maskingMs"], (int, float))
    assert body["maskingMs"] >= 0
    assert body["spans"] == [
        {
            "start": 12,
            "end": 26,
            "kind": "aadhaar",
            "token": "<AADHAAR_1>",
        }
    ]
    assert len(fake_llm.calls) == 1
    assert "1234 5678 9012" not in fake_llm.calls[0]
    assert "<AADHAAR_1>" in fake_llm.calls[0]
    assert BANK_SUPPORT_SYSTEM_PROMPT in fake_llm.calls[0]


def test_chat_spans_use_utf16_offsets_for_emoji(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
):
    """Emoji before PII count as two UTF-16 code units, matching JS slicing."""
    message = "😀 mera aadhar 1234 5678 9012 hai"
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
    span = response.json()["spans"][0]
    # Python code points give 14; UTF-16 code units give 15 because of the emoji.
    assert span["start"] == 15
    assert span["end"] == 29
    assert span["kind"] == "aadhaar"
    encoded = message.encode("utf-16-le")
    highlighted = encoded[span["start"] * 2 : span["end"] * 2].decode("utf-16-le")
    assert highlighted == "1234 5678 9012"
    expected_prompt = (
        f"system: {BANK_SUPPORT_SYSTEM_PROMPT}\n\n"
        "user: 😀 mera aadhar <AADHAAR_1> hai"
    )
    assert fake_llm.calls == [expected_prompt]


def test_chat_bank_prompt_not_injected_on_completions(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
):
    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json={
            "model": "openai/gpt-oss-20b",
            "messages": [{"role": "user", "content": "hello"}],
        },
    )

    assert response.status_code == 200
    assert len(fake_llm.calls) == 1
    assert BANK_SUPPORT_SYSTEM_PROMPT not in fake_llm.calls[0]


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
    assert body["id"].startswith("chatcmpl-")
    assert body["object"] == "chat.completion"
    assert isinstance(body["created"], int)
    assert body["model"] == "openai/gpt-oss-20b"
    assert body["choices"][0]["index"] == 0
    assert body["choices"][0]["message"]["role"] == "assistant"
    assert body["choices"][0]["message"]["content"] == "Aadhaar 1234 5678 9012 verified."
    assert body["choices"][0]["finish_reason"] == "stop"
    assert set(body["usage"]) == {"prompt_tokens", "completion_tokens", "total_tokens"}

    assert len(llm.calls) == 1
    sent = llm.calls[0]
    assert "You are a bank support assistant." in sent
    assert "1234 5678 9012" not in sent
    assert "<AADHAAR_1>" in sent
    assert BANK_SUPPORT_SYSTEM_PROMPT not in sent


def test_completions_masks_system_history_and_user_messages(
    api_client: TestClient,
    raw_api_key: str,
):
    llm = FakeLLM(response="ok")
    api_client.app.dependency_overrides[get_llm_client] = lambda: llm

    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json={
            "model": "openai/gpt-oss-20b",
            "messages": [
                {"role": "system", "content": "support call 9000000000"},
                {"role": "assistant", "content": "aadhaar 1234 5678 9012"},
                {"role": "user", "content": "pan ABCDE1234F"},
            ],
        },
    )

    assert response.status_code == 200
    sent = llm.calls[0]
    for raw in ("9000000000", "1234 5678 9012", "ABCDE1234F"):
        assert raw not in sent
    for token in ("<PHONE_1>", "<AADHAAR_1>", "<PAN_1>"):
        assert token in sent


def test_completions_literal_token_does_not_collide_with_real_pii(
    api_client: TestClient,
    raw_api_key: str,
):
    llm = FakeLLM(response="PAN <PAN_2> and literal <PAN_1>")
    api_client.app.dependency_overrides[get_llm_client] = lambda: llm

    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json={
            "model": "openai/gpt-oss-20b",
            "messages": [
                {"role": "user", "content": "pan ABCDE1234F and literal <PAN_1>"}
            ],
        },
    )

    assert response.status_code == 200
    sent = llm.calls[0]
    assert "ABCDE1234F" not in sent
    assert "<PAN_2>" in sent
    assert "literal <PAN_1>" in sent
    assert response.json()["choices"][0]["message"]["content"] == (
        "PAN ABCDE1234F and literal <PAN_1>"
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"model": "test", "messages": [{"role": "user", "content": "hi"}], "stream": True},
        {
            "model": "test",
            "messages": [
                {
                    "role": "user",
                    "content": [{"type": "text", "text": "hi"}],
                }
            ],
        },
        {"model": "test", "messages": [{"role": "user", "content": None}]},
        {
            "model": "test",
            "messages": [{"role": "user", "content": "hi", "tool_calls": []}],
        },
        {"model": "test", "messages": [{"role": "user", "content": "hi"}], "tools": []},
    ],
)
def test_completions_rejects_streaming_and_unsupported_content(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
    payload: dict,
):
    response = api_client.post(
        "/v1/chat/completions",
        headers=_chat_headers(raw_api_key),
        json=payload,
    )

    assert response.status_code == 422
    assert response.json()["detail"]["error"]["code"] == "invalid_request"
    assert fake_llm.calls == []


def test_detection_error_blocks_llm_call(
    api_client: TestClient,
    raw_api_key: str,
    fake_llm: FakeLLM,
):
    class BadDetector:
        kind = "bad"

        def detect(self, text):
            raise RuntimeError("detector failed on 1234 5678 9012")

    api_client.app.dependency_overrides[get_detector_list] = lambda: [BadDetector()]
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

    assert response.status_code == 500
    assert fake_llm.calls == []
    assert "1234 5678 9012" not in response.text
    rows = api_client.get("/api/audit", headers=_auth(raw_api_key)).json()
    assert len(rows) == 1
    assert rows[0]["status"] == "failed"
    assert rows[0]["reasonCode"] == "detection_error"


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
