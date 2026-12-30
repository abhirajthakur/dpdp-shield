"""Chat routes: POST /chat endpoint (demo screen)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from dpdp_shield.api.deps import (
    get_api_key_id,
    get_audit_log_store,
    get_detector_list,
    get_llm_client,
)
from dpdp_shield.api.errors import blocked_request
from dpdp_shield.api.schemas import ChatRequest, ChatResponse
from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.domain.ports import LLM, AuditLog, Detector
from dpdp_shield.services.pipeline import run_pipeline

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    api_key_id: Annotated[uuid.UUID, Depends(get_api_key_id)],
    detectors: Annotated[list[Detector], Depends(get_detector_list)],
    llm: Annotated[LLM, Depends(get_llm_client)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log_store)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChatResponse:
    """POST /chat — demo route returning reply, decision and token count.

    Fail-closed: missing fields, unknown purpose or PII in an ID blocks the
    call. Raw PII never reaches the LLM or the audit log. Token mapping is
    in-memory and discarded after the request.
    """
    result = run_pipeline(
        text=request.message,
        user_id=request.end_user_id,
        purpose=request.purpose,
        consent_ref=request.consent_ref,
        api_key_id=api_key_id,
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
        allowed_purposes=settings.allowed_purposes,
    )

    if result.decision == "block":
        raise blocked_request(result.error, result.error_code)

    return ChatResponse(
        reply=result.restored_response or result.masked_text,
        decision=result.decision,
        tokensCount=result.audit_entry.tokens_count,
    )
