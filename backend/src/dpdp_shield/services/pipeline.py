"""Pipeline: validate -> detect -> tokenize -> LLM -> restore -> audit.

Fail-closed: if the end user ID, purpose, consent reference or message is
missing, the purpose is not allowed, an ID contains PII, or detection, the LLM
call or restoration fails, the LLM is not used or the reply is not returned.
Raw PII and message text never reach the LLM or the audit trail.

Token mapping is in-memory and discarded after each request. The audit entry
records metadata and PII counts only.
"""

from __future__ import annotations

import time
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone

from dpdp_shield.domain.models import AuditEntry, ChatMessage, MaskedSpan, PiiCount
from dpdp_shield.domain.ports import LLM, AuditLog, Detector
from dpdp_shield.services.tokenizer import restore, tokenize_many, tokenize_with_spans


@dataclass(frozen=True)
class PipelineTimings:
    """Wall-clock timings for one pipeline call, in milliseconds."""

    mask_ms: float = 0.0
    llm_ms: float = 0.0
    restore_ms: float = 0.0
    total_ms: float = 0.0


@dataclass
class PipelineResult:
    """Result of running the pipeline on a single message or conversation."""

    status: str  # "sent", "blocked" or "failed"
    masked_text: str  # text sent to LLM (empty when not sent)
    llm_response: str | None  # raw LLM response (None when unavailable)
    restored_response: str | None  # LLM response with tokens restored
    audit_entry: AuditEntry
    error: str | None  # safe error message, never exception text
    error_code: str
    timings: PipelineTimings
    mask_spans: tuple[MaskedSpan, ...] = ()

    @property
    def decision(self) -> str:
        """Backwards-compatible allow/block view of the pipeline result."""
        return "allow" if self.status == "sent" else "block"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _contains_pii(text: str, detectors: Sequence[Detector]) -> bool:
    return any(det.detect(text) for det in detectors)


def _counts(tokens: Sequence) -> tuple[PiiCount, ...]:
    counts = Counter(token.kind for token in tokens)
    return tuple(PiiCount(kind=kind, count=count) for kind, count in sorted(counts.items()))


def run_pipeline(
    *,
    text: str | None = None,
    messages: list[ChatMessage] | None = None,
    system_prompt: str | None = None,
    user_id: str | None = None,
    purpose: str | None = None,
    consent_ref: str | None = None,
    api_key_id: uuid.UUID,
    owner_user_id: uuid.UUID,
    detectors: list[Detector],
    llm: LLM,
    audit_log: AuditLog,
    allowed_purposes: Sequence[str] | None = None,
) -> PipelineResult:
    """Run the full DPDP Shield pipeline on a message or conversation.

    Every call appends exactly one audit entry. Validation rejections are
    ``blocked``; operational failures are ``failed``; completed model calls
    are ``sent``. Rejected caller values are never written to the entry.
    """
    started = time.perf_counter()
    provider = llm.provider
    model = llm.model

    def finish(
        *,
        status: str,
        error_code: str = "",
        error: str | None = None,
        end_user_id: str | None = None,
        saved_purpose: str | None = None,
        consent_ref_value: str | None = None,
        counts: tuple[PiiCount, ...] = (),
        masked_text: str = "",
        llm_response: str | None = None,
        restored_response: str | None = None,
        mask_ms: float = 0.0,
        llm_ms: float = 0.0,
        restore_ms: float = 0.0,
        mask_spans: tuple[MaskedSpan, ...] = (),
    ) -> PipelineResult:
        timings = PipelineTimings(
            mask_ms=round(mask_ms, 3),
            llm_ms=round(llm_ms, 3),
            restore_ms=round(restore_ms, 3),
            total_ms=round((time.perf_counter() - started) * 1000, 3),
        )
        entry = AuditEntry(
            owner_user_id=owner_user_id,
            api_key_id=api_key_id,
            end_user_id=end_user_id,
            purpose=saved_purpose,
            consent_ref=consent_ref_value,
            provider=provider,
            model=model,
            pii_counts=counts,
            status=status,
            reason_code=error_code,
            timestamp=_now(),
        )
        audit_log.append(entry)
        return PipelineResult(
            status=status,
            masked_text=masked_text,
            llm_response=llm_response,
            restored_response=restored_response,
            audit_entry=entry,
            error=error,
            error_code=error_code,
            timings=timings,
            mask_spans=mask_spans,
        )

    clean_user_id = (user_id or "").strip()
    clean_purpose = (purpose or "").strip()
    clean_consent = (consent_ref or "").strip()
    has_text = bool((text or "").strip()) if messages is None else bool(
        messages and any(message.content.strip() for message in messages)
    )

    # --- Required fields and allowed purpose (fail closed) ---
    if not clean_user_id:
        return finish(
            status="blocked",
            error_code="missing_end_user_id",
            error="missing end user id",
        )
    if not clean_purpose:
        return finish(
            status="blocked",
            error_code="missing_purpose",
            error="missing purpose",
        )
    if allowed_purposes is not None and clean_purpose not in allowed_purposes:
        return finish(
            status="blocked",
            error_code="unknown_purpose",
            error="unknown purpose",
        )
    if not clean_consent:
        return finish(
            status="blocked",
            error_code="missing_consent",
            error="missing consent reference",
        )
    if not has_text:
        return finish(
            status="blocked",
            error_code="missing_message",
            error="missing message",
        )

    # --- Reject PII in the end user ID or consent reference ---
    mask_started = time.perf_counter()
    try:
        user_id_has_pii = _contains_pii(clean_user_id, detectors)
        consent_has_pii = _contains_pii(clean_consent, detectors)
    except Exception:  # noqa: BLE001 - fail closed on detector error
        return finish(
            status="failed",
            error_code="detection_error",
            error="Text processing failed",
            mask_ms=(time.perf_counter() - mask_started) * 1000,
        )

    if user_id_has_pii or consent_has_pii:
        if user_id_has_pii:
            code, message = "pii_in_end_user_id", "PII in end user id"
        else:
            code, message = "pii_in_consent_ref", "PII in consent reference"
        return finish(
            status="blocked",
            error_code=code,
            error=message,
            mask_ms=(time.perf_counter() - mask_started) * 1000,
        )

    # --- Detect and tokenize PII spans (map lives in memory only) ---
    mask_spans: tuple[MaskedSpan, ...] = ()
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
            masked_messages = []
            masked_text, tokens, token_to_value, spans = tokenize_with_spans(
                text or "", detectors
            )
            mask_spans = tuple(spans)
    except Exception:  # noqa: BLE001 - fail closed on detector/tokenizer error
        return finish(
            status="failed",
            error_code="detection_error",
            error="Text processing failed",
            end_user_id=clean_user_id,
            saved_purpose=clean_purpose,
            consent_ref_value=clean_consent,
            mask_ms=(time.perf_counter() - mask_started) * 1000,
        )
    mask_ms = (time.perf_counter() - mask_started) * 1000
    counts = _counts(tokens)

    # --- Call LLM with masked text only ---
    llm_started = time.perf_counter()
    try:
        if messages is not None:
            llm_response = llm.generate_chat(masked_messages)
        elif system_prompt is not None:
            llm_response = llm.generate_chat(
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": masked_text},
                ]
            )
        else:
            llm_response = llm.generate(masked_text)
    except Exception:  # noqa: BLE001 - fail closed on provider error
        return finish(
            status="failed",
            error_code="llm_error",
            error="Model request failed",
            end_user_id=clean_user_id,
            saved_purpose=clean_purpose,
            consent_ref_value=clean_consent,
            counts=counts,
            masked_text=masked_text,
            mask_ms=mask_ms,
            llm_ms=(time.perf_counter() - llm_started) * 1000,
            mask_spans=mask_spans,
        )
    llm_ms = (time.perf_counter() - llm_started) * 1000

    # --- Restore tokens in LLM response using in-memory map ---
    restore_started = time.perf_counter()
    try:
        restored_response = restore(llm_response, token_to_value)
    except Exception:  # noqa: BLE001 - fail closed on restore error
        return finish(
            status="failed",
            error_code="restore_error",
            error="Response processing failed",
            end_user_id=clean_user_id,
            saved_purpose=clean_purpose,
            consent_ref_value=clean_consent,
            counts=counts,
            masked_text=masked_text,
            llm_response=llm_response,
            mask_ms=mask_ms,
            llm_ms=llm_ms,
            restore_ms=(time.perf_counter() - restore_started) * 1000,
            mask_spans=mask_spans,
        )
    restore_ms = (time.perf_counter() - restore_started) * 1000

    return finish(
        status="sent",
        end_user_id=clean_user_id,
        saved_purpose=clean_purpose,
        consent_ref_value=clean_consent,
        counts=counts,
        masked_text=masked_text,
        llm_response=llm_response,
        restored_response=restored_response,
        mask_ms=mask_ms,
        llm_ms=llm_ms,
        restore_ms=restore_ms,
        mask_spans=mask_spans,
    )
