"""Pipeline: check purpose -> detect -> tokenize -> LLM -> restore -> audit.

Fail-closed: if purpose or consent is missing, or detection/tokenize/LLM
errors, the LLM is not called. Raw PII never reaches the LLM or the audit
log -- only masked text and tokens.

Token mapping is in-memory and discarded after each request. DPDP Shield does
not store end customer PII.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from dpdp_shield.domain.models import AuditEntry, Span
from dpdp_shield.domain.ports import LLM, AuditLog, Detector
from dpdp_shield.services.tokenizer import restore, tokenize


@dataclass
class PipelineResult:
    """Result of running the pipeline on a single message."""

    decision: str  # "allow" or "block"
    masked_text: str  # text sent to LLM (empty when blocked)
    llm_response: str | None  # raw LLM response (None when blocked)
    restored_response: str | None  # LLM response with tokens restored (None when blocked)
    audit_entry: AuditEntry
    error: str | None  # error message when decision is "block"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_pipeline(
    text: str,
    user_id: str,
    purpose: str,
    consent_ref: str,
    api_key_id: uuid.UUID,
    detectors: list[Detector],
    llm: LLM,
    audit_log: AuditLog,
) -> PipelineResult:
    """Run the full DPDP Shield pipeline on ``text``.

    Steps:
      1. Check purpose and consent reference (fail closed if missing).
      2. Detect PII spans using registered detectors.
      3. Tokenize: replace spans with tokens, keep map in memory only.
      4. Call LLM with masked text only.
      5. Restore tokens in the LLM response using the in-memory map.
      6. Append an audit entry (masked text only).
    """
    # --- Step 1: purpose and consent check (fail closed) ---
    if not purpose or not purpose.strip():
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose or "",
            consent_ref=consent_ref or "",
            masked_text="",
            tokens_count=0,
            timestamp=_now(),
            decision="block",
            reason="missing purpose",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text="",
            llm_response=None,
            restored_response=None,
            audit_entry=entry,
            error="missing purpose",
        )

    if not consent_ref or not consent_ref.strip():
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose,
            consent_ref=consent_ref or "",
            masked_text="",
            tokens_count=0,
            timestamp=_now(),
            decision="block",
            reason="missing consent reference",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text="",
            llm_response=None,
            restored_response=None,
            audit_entry=entry,
            error="missing consent reference",
        )

    # --- Step 2: detect PII spans ---
    try:
        all_spans: list[Span] = []
        for det in detectors:
            all_spans.extend(det.detect(text))
    except Exception as exc:  # fail closed on detection error  # noqa: BLE001
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose,
            consent_ref=consent_ref,
            masked_text="",
            tokens_count=0,
            timestamp=_now(),
            decision="block",
            reason=f"detection error: {exc}",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text="",
            llm_response=None,
            restored_response=None,
            audit_entry=entry,
            error=f"detection error: {exc}",
        )

    # --- Step 3: tokenize (replace spans with tokens, keep map in memory) ---
    try:
        masked_text, tokens, token_to_value = tokenize(text, detectors)
    except Exception as exc:  # fail closed on tokenize error  # noqa: BLE001
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose,
            consent_ref=consent_ref,
            masked_text="",
            tokens_count=0,
            timestamp=_now(),
            decision="block",
            reason=f"tokenize error: {exc}",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text="",
            llm_response=None,
            restored_response=None,
            audit_entry=entry,
            error=f"tokenize error: {exc}",
        )

    # --- Step 4: call LLM with masked text only ---
    try:
        llm_response = llm.generate(masked_text)
    except Exception as exc:  # fail closed on LLM error  # noqa: BLE001
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose,
            consent_ref=consent_ref,
            masked_text=masked_text,
            tokens_count=len(tokens),
            timestamp=_now(),
            decision="block",
            reason=f"LLM error: {exc}",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text=masked_text,
            llm_response=None,
            restored_response=None,
            audit_entry=entry,
            error=f"LLM error: {exc}",
        )

    # --- Step 5: restore tokens in LLM response using in-memory map ---
    try:
        restored_response = restore(llm_response, token_to_value)
    except Exception as exc:  # fail closed on restore error  # noqa: BLE001
        entry = AuditEntry(
            api_key_id=api_key_id,
            user_id=user_id,
            purpose=purpose,
            consent_ref=consent_ref,
            masked_text=masked_text,
            tokens_count=len(tokens),
            timestamp=_now(),
            decision="block",
            reason=f"restore error: {exc}",
        )
        audit_log.append(entry)
        return PipelineResult(
            decision="block",
            masked_text=masked_text,
            llm_response=llm_response,
            restored_response=None,
            audit_entry=entry,
            error=f"restore error: {exc}",
        )

    # --- Step 6: audit log (masked text only) ---
    entry = AuditEntry(
        api_key_id=api_key_id,
        user_id=user_id,
        purpose=purpose,
        consent_ref=consent_ref,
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
    )
