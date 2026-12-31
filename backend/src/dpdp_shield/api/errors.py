"""Helpers for API error responses."""

from __future__ import annotations

from fastapi import HTTPException

from dpdp_shield.api.schemas import ErrorDetail, ErrorResponse


def blocked_request(error: str | None, code: str | None = None) -> HTTPException:
    """Return a 400 HTTPException for a fail-closed pipeline block."""
    return HTTPException(
        status_code=400,
        detail=ErrorResponse(
            error=ErrorDetail(
                code=code or "pipeline_blocked",
                message=error or "pipeline blocked",
            ),
        ).model_dump(by_alias=True),
    )


def failed_request(error: str | None, code: str | None = None) -> HTTPException:
    """Return a fail-closed 5xx response for an operational pipeline failure."""
    status_code = 502 if code == "llm_error" else 500
    return HTTPException(
        status_code=status_code,
        detail=ErrorResponse(
            error=ErrorDetail(
                code=code or "pipeline_failed",
                message=error or "pipeline failed",
            ),
        ).model_dump(by_alias=True),
    )
