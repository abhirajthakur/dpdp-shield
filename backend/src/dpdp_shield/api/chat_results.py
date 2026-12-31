"""Shared logging and error mapping for chat pipeline results."""

from __future__ import annotations

from dpdp_shield.api.errors import blocked_request, failed_request
from dpdp_shield.core.logging import log_event
from dpdp_shield.services.pipeline import PipelineResult


def log_pipeline_result(result: PipelineResult) -> None:
    """Log safe outcome and timing fields (never message text or IDs)."""
    log_event(
        "chat_pipeline",
        status=result.status,
        reasonCode=result.error_code or None,
        maskMs=result.timings.mask_ms,
        llmMs=result.timings.llm_ms,
        restoreMs=result.timings.restore_ms,
        totalMs=result.timings.total_ms,
        piiTotal=sum(item.count for item in result.audit_entry.pii_counts),
    )


def raise_for_pipeline(result: PipelineResult) -> None:
    """Raise the safe API error for a blocked or failed pipeline result."""
    if result.status == "blocked":
        raise blocked_request(result.error, result.error_code)
    if result.status == "failed":
        raise failed_request(result.error, result.error_code)
