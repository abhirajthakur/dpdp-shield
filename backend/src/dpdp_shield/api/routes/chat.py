"""Chat routes: POST /chat endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from dpdp_shield.api.schemas import ChatRequest, ChatResponse, ErrorDetail, ErrorResponse
from dpdp_shield.core.config import settings
from dpdp_shield.registry import build_audit_log, build_detectors, build_llm, build_vault
from dpdp_shield.services.pipeline import run_pipeline

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """POST /chat — process a user message and return an LLM reply.

    Fail-closed: missing purpose or consent ref blocks the call.
    Raw PII never reaches the LLM or the audit log.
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
                error=ErrorDetail(
                    code="missing_consent", message="consent reference is required"
                ),
            ).model_dump(by_alias=True),
        )

    # Get dependencies from the shared registry.
    detectors = build_detectors(settings)
    vault = build_vault(settings)
    llm = build_llm(settings)
    audit_log = build_audit_log(settings)

    # Run the full pipeline.
    result = run_pipeline(
        text=request.message,
        user_id=request.userId,
        purpose=request.purpose,
        consent_ref=request.consentRef,
        detectors=detectors,
        vault=vault,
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
