"""Chat routes: POST /chat endpoint (demo screen)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from dpdp_shield.api.audit_recorder import ChatAuditRecorder
from dpdp_shield.api.chat_results import log_pipeline_result, raise_for_pipeline
from dpdp_shield.api.deps import (
    get_api_key_principal,
    get_chat_audit_recorder,
    get_detector_list,
    get_llm_client,
)
from dpdp_shield.api.schemas import ChatRequest, ChatResponse, MaskedSpanResponse
from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.domain.models import ApiKeyPrincipal
from dpdp_shield.domain.ports import LLM, Detector
from dpdp_shield.services.pipeline import run_pipeline

router = APIRouter(tags=["chat"])

BANK_SUPPORT_SYSTEM_PROMPT = (
    "You are a bank support assistant for an Indian bank. Answer the customer's "
    "question clearly and concisely, in the same language they use. Personal "
    "details may appear as tokens such as <AADHAAR_1>; treat them as placeholders "
    "and repeat the tokens exactly when needed. Never ask for passwords, PINs or "
    "full card numbers."
)


def _utf16_offset(text: str, index: int) -> int:
    """Convert a Python code-point index into a UTF-16 code-unit offset."""
    return len(text[:index].encode("utf-16-le", errors="surrogatepass")) // 2


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    recorder: Annotated[ChatAuditRecorder, Depends(get_chat_audit_recorder)],
    principal: Annotated[ApiKeyPrincipal, Depends(get_api_key_principal)],
    detectors: Annotated[list[Detector], Depends(get_detector_list)],
    llm: Annotated[LLM, Depends(get_llm_client)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChatResponse:
    """POST /chat — demo route returning reply, decision, token count and spans.

    Fail-closed: missing fields, unknown purpose or PII in an ID blocks the
    call. Raw PII and message text never reach the LLM or the audit trail.
    """
    result = run_pipeline(
        text=request.message,
        system_prompt=BANK_SUPPORT_SYSTEM_PROMPT,
        user_id=request.end_user_id,
        purpose=request.purpose,
        consent_ref=request.consent_ref,
        api_key_id=principal.api_key_id,
        owner_user_id=principal.owner_user_id,
        detectors=detectors,
        llm=llm,
        audit_log=recorder,
        allowed_purposes=settings.allowed_purposes,
    )
    log_pipeline_result(result)
    raise_for_pipeline(result)

    message = request.message or ""
    return ChatResponse(
        reply=result.restored_response or result.masked_text,
        decision=result.decision,
        tokensCount=sum(item.count for item in result.audit_entry.pii_counts),
        maskingMs=result.timings.mask_ms,
        spans=[
            MaskedSpanResponse(
                start=_utf16_offset(message, span.start),
                end=_utf16_offset(message, span.end),
                kind=span.kind,
                token=span.token,
            )
            for span in result.mask_spans
        ],
    )
