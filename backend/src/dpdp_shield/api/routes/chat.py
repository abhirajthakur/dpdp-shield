"""Chat routes: POST /chat endpoint."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from dpdp_shield.api.deps import (
    get_api_key_id,
    get_audit_log_store,
    get_detector_list,
    get_llm_client,
)
from dpdp_shield.api.schemas import ChatRequest, ChatResponse, ErrorDetail, ErrorResponse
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
) -> ChatResponse:
    """POST /chat — process a user message and return an LLM reply.

    Fail-closed: missing purpose or consent ref blocks the call.
    Raw PII never reaches the LLM or the audit log.
    Token mapping is in-memory and discarded after the request.
    """
    # Validate purpose and consent (fail closed).
    if not request.purpose or not request.purpose.strip():
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="missing_purpose", message="purpose is required"),
            ).model_dump(by_alias=True),
        )

    if not request.consentRef or not request.consentRef.strip():
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(code="missing_consent", message="consent reference is required"),
            ).model_dump(by_alias=True),
        )

    # Run the full pipeline (stateless, no vault).
    result = run_pipeline(
        text=request.message,
        api_key_id=api_key_id,
        user_id=request.userId,
        purpose=request.purpose,
        consent_ref=request.consentRef,
        detectors=detectors,
        llm=llm,
        audit_log=audit_log,
    )

    # Fail-closed: if the pipeline blocked, return an error.
    if result.decision == "block":
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code=result.error or "pipeline_blocked",
                    message=result.error or "pipeline blocked",
                ),
            ).model_dump(by_alias=True),
        )

    return ChatResponse(
        reply=result.restored_response or result.masked_text,
        decision=result.decision,
        tokensCount=result.audit_entry.tokens_count,
    )
