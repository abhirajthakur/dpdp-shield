"""Pipeline: check end user ID, purpose and consent -> detect -> tokenize -> LLM -> restore -> audit.

Fail-closed: if the end user ID, purpose or consent reference is missing, the
purpose is not allowed, an ID contains PII, or detection/tokenize/LLM errors,
the LLM is not called. Raw PII never reaches the LLM or the audit log -- only
masked text and tokens.

Token mapping is in-memory and discarded after each request. DPDP Shield does
not store end customer PII.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from dpdp_shield.domain.models import AuditEntry, ChatMessage
from dpdp_shield.domain.ports import LLM, AuditLog, Detector
from dpdp_shield.services.tokenizer import restore, tokenize, tokenize_many


@dataclass
class PipelineResult:
    """Result of running the pipeline on a single message or conversation."""

    decision: str  # "allow" or "block"
    masked_text: str  # text sent to LLM (empty when blocked)
    llm_response: str | None  # raw LLM response (None when blocked)
    restored_response: str | None  # LLM response with tokens restored (None when blocked)
    audit_entry: AuditEntry
    error: str | None  # error message when decision is "block"
    error_code: str = ""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _block(
    *,
    api_key_id: uuid.UUID,
    user_id: str,
    purpose: str,
    consent_ref: str,
    reason: str,
    error_code: str,
    audit_log: AuditLog,
    masked_text: str = "",
    tokens_count: int = 0,
    llm_response: str | None = None,
) -> PipelineResult:
    entry = AuditEntry(
        api_key_id=api_key_id,
        user_id=user_id,
        purpose=purpose,
        consent_ref=consent_ref,
        masked_text=masked_text,
        tokens_count=tokens_count,
        timestamp=_now(),
        decision="block",
        reason=reason,
    )
    audit_log.append(entry)
    return PipelineResult(
        decision="block",
        masked_text=masked_text,
        llm_response=llm_response,
        restored_response=None,
        audit_entry=entry,
        error=reason,
        error_code=error_code,
    )


def _contains_pii(text: str, detectors: Sequence[Detector]) -> bool:
    return any(det.detect(text) for det in detectors)


def run_pipeline(
    *,
    text: str | None = None,
    messages: list[ChatMessage] | None = None,
    user_id: str | None = None,
    purpose: str | None = None,
    consent_ref: str | None = None,
    api_key_id: uuid.UUID,
    detectors: list[Detector],
    llm: LLM,
    audit_log: AuditLog,
    allowed_purposes: Sequence[str] | None = None,
) -> PipelineResult:
    """Run the full DPDP Shield pipeline on a message or conversation.

    Steps:
      1. Check end user ID, purpose and consent reference (fail closed).
      2. Reject PII in the end user ID or consent reference.
      3. Detect and tokenize PII spans, keeping the map in memory only.
      4. Call the LLM with masked text only.
      5. Restore tokens in the LLM response using the in-memory map.
      6. Append an audit entry (masked text only).
    """
    clean_user_id = (user_id or "").strip()
    clean_purpose = (purpose or "").strip()
    clean_consent = (consent_ref or "").strip()

    # --- Step 1: required fields and allowed purpose (fail closed) ---
    if not clean_user_id:
        return _block(
            api_key_id=api_key_id,
            user_id="",
            purpose="",
            consent_ref="",
            reason="missing end user id",
            error_code="missing_end_user_id",
            audit_log=audit_log,
        )

    if not clean_purpose:
        return _block(
            api_key_id=api_key_id,
            user_id="",
            purpose="",
            consent_ref="",
            reason="missing purpose",
            error_code="missing_purpose",
            audit_log=audit_log,
        )

    if allowed_purposes is not None and clean_purpose not in allowed_purposes:
        return _block(
            api_key_id=api_key_id,
            user_id="",
            purpose="",
            consent_ref="",
            reason="unknown purpose",
            error_code="unknown_purpose",
            audit_log=audit_log,
        )

    if not clean_consent:
        return _block(
            api_key_id=api_key_id,
            user_id="",
            purpose="",
            consent_ref="",
            reason="missing consent reference",
            error_code="missing_consent",
            audit_log=audit_log,
        )

    # --- Step 2: reject PII in the end user ID or consent reference ---
    try:
        user_id_has_pii = _contains_pii(clean_user_id, detectors)
        consent_has_pii = _contains_pii(clean_consent, detectors)
    except Exception as exc:  # fail closed on detection error  # noqa: BLE001
        return _block(
            api_key_id=api_key_id,
            user_id="",
            purpose="",
            consent_ref="",
            reason=f"detection error: {exc}",
            error_code="detection_error",
            audit_log=audit_log,
        )

    if user_id_has_pii or consent_has_pii:
        reason = "PII in end user id" if user_id_has_pii else "PII in consent reference"
        error_code = "pii_in_end_user_id" if user_id_has_pii else "pii_in_consent_ref"
        return _block(
            api_key_id=api_key_id,
            user_id="" if user_id_has_pii else clean_user_id,
            purpose=clean_purpose,
            consent_ref="" if consent_has_pii else clean_consent,
            reason=reason,
            error_code=error_code,
            audit_log=audit_log,
        )

    # --- Step 3: detect and tokenize PII spans (map lives in memory only) ---
    masked_messages: list[dict[str, str]] = []
    try:
        if messages is not None:
            masked_contents, tokens, token_to_value = tokenize_many(
                [message.content for message in messages],
                detectors,
            )
            masked_messages = [
                {"role": message.role, "content": masked_content}
                for message, masked_content in zip(messages, masked_contents, strict=True)
            ]
            masked_text = "\n".join(masked_contents)
        else:
            masked_text, tokens, token_to_value = tokenize(text or "", detectors)
    except Exception as exc:  # fail closed on detection error  # noqa: BLE001
        return _block(
            api_key_id=api_key_id,
            user_id=clean_user_id,
            purpose=clean_purpose,
            consent_ref=clean_consent,
            reason=f"detection error: {exc}",
            error_code="detection_error",
            audit_log=audit_log,
        )

    # --- Step 4: call LLM with masked text only ---
    try:
        if messages is not None:
            llm_response = llm.generate_chat(masked_messages)
        else:
            llm_response = llm.generate(masked_text)
    except Exception as exc:  # fail closed on LLM error  # noqa: BLE001
        return _block(
            api_key_id=api_key_id,
            user_id=clean_user_id,
            purpose=clean_purpose,
            consent_ref=clean_consent,
            masked_text=masked_text,
            tokens_count=len(tokens),
            reason=f"LLM error: {exc}",
            error_code="llm_error",
            audit_log=audit_log,
        )

    # --- Step 5: restore tokens in LLM response using in-memory map ---
    try:
        restored_response = restore(llm_response, token_to_value)
    except Exception as exc:  # fail closed on restore error  # noqa: BLE001
        return _block(
            api_key_id=api_key_id,
            user_id=clean_user_id,
            purpose=clean_purpose,
            consent_ref=clean_consent,
            masked_text=masked_text,
            tokens_count=len(tokens),
            llm_response=llm_response,
            reason=f"restore error: {exc}",
            error_code="restore_error",
            audit_log=audit_log,
        )

    # --- Step 6: audit log (masked text only) ---
    entry = AuditEntry(
        api_key_id=api_key_id,
        user_id=clean_user_id,
        purpose=clean_purpose,
        consent_ref=clean_consent,
        masked_text=masked_text,
        tokens_count=len(tokens),
        timestamp=_now(),
        decision="allow",
        reason="",
    )
    audit_log.append(entry)

    return PipelineResult(
        decision="allow",
        masked_text=masked_text,
        llm_response=llm_response,
        restored_response=restored_response,
        audit_entry=entry,
        error=None,
        error_code="",
    )
