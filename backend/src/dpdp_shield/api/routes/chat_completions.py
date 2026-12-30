"""OpenAI-compatible chat completions route: POST /v1/chat/completions.

This is the product endpoint: an app can use its normal OpenAI client by
pointing the base URL at DPDP Shield and sending three extra headers:
``X-End-User-Id``, ``X-Purpose`` and ``X-Consent-Ref``.
"""

from __future__ import annotations

import time
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header

from dpdp_shield.api.deps import (
    get_api_key_id,
    get_audit_log_store,
    get_detector_list,
    get_llm_client,
)
from dpdp_shield.api.errors import blocked_request
from dpdp_shield.api.schemas import (
    ChatCompletionChoice,
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionUsage,
)
from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.domain.models import ChatMessage
from dpdp_shield.domain.ports import LLM, AuditLog, Detector
from dpdp_shield.services.pipeline import run_pipeline

router = APIRouter(tags=["chat-completions"])


@router.post("/v1/chat/completions", response_model=ChatCompletionResponse)
def chat_completions(
    request: ChatCompletionRequest,
    api_key_id: Annotated[uuid.UUID, Depends(get_api_key_id)],
    detectors: Annotated[list[Detector], Depends(get_detector_list)],
    llm: Annotated[LLM, Depends(get_llm_client)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log_store)],
    settings: Annotated[Settings, Depends(get_settings)],
    end_user_id: Annotated[str | None, Header(alias="X-End-User-Id")] = None,
    purpose: Annotated[str | None, Header(alias="X-Purpose")] = None,
    consent_ref: Annotated[str | None, Header(alias="X-Consent-Ref")] = None,
) -> ChatCompletionResponse:
    """Run an OpenAI-style conversation through the DPDP Shield pipeline.

    The full conversation is masked before it reaches the model and tokens
    are restored in the assistant reply. Missing headers, unknown purpose or
    PII in an ID returns 400 without calling the model.
    """
    result = run_pipeline(
        messages=[
            ChatMessage(role=message.role, content=message.content)
            for message in request.messages
        ],
        user_id=end_user_id,
        purpose=purpose,
        consent_ref=consent_ref,
        api_key_id=api_key_id,
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
        allowed_purposes=settings.allowed_purposes,
    )

    if result.decision == "block":
        raise blocked_request(result.error, result.error_code)

    return ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4()}",
        created=int(time.time()),
        model=request.model,
        choices=[
            ChatCompletionChoice(
                index=0,
                message=ChatCompletionMessage(
                    role="assistant",
                    content=result.restored_response or "",
                ),
                finish_reason="stop",
            )
        ],
        usage=ChatCompletionUsage(
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
        ),
    )
