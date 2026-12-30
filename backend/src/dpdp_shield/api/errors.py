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
