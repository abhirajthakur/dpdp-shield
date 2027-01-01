"""Erasure routes: delete an end user's visible audit trail.

End users are the customers whose data appears in messages; they are not
internal platform users who own API keys. This route is authenticated with
an API key and scoped to its owner.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from dpdp_shield.api.deps import get_detector_list, get_erasure_stores
from dpdp_shield.api.schemas import (
    ErasureReceiptResponse,
    ErrorDetail,
    ErrorResponse,
    RetainedRecordResponse,
)
from dpdp_shield.domain.ports import Detector, ErasureStore
from dpdp_shield.services.erasure import erase_user

router = APIRouter(tags=["erasure"])


@router.delete("/end-users/{end_user_id}", response_model=ErasureReceiptResponse)
def erase_end_user(
    end_user_id: str,
    detectors: Annotated[list[Detector], Depends(get_detector_list)],
    stores: Annotated[list[ErasureStore], Depends(get_erasure_stores)],
) -> ErasureReceiptResponse:
    """Erase one end user for the calling API key's owner.

    Earlier audit rows are hidden from GET /audit, never edited or deleted.
    """
    target = end_user_id.strip()
    if not target:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="missing_end_user_id", message="missing end user id"
                ),
            ).model_dump(by_alias=True),
        )
    try:
        has_pii = any(detector.detect(target) for detector in detectors)
    except Exception:  # noqa: BLE001 - fail closed on detector error
        raise HTTPException(
            status_code=500,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="detection_error", message="Text processing failed"
                ),
            ).model_dump(by_alias=True),
        ) from None
    if has_pii:
        raise HTTPException(
            status_code=400,
            detail=ErrorResponse(
                error=ErrorDetail(
                    code="pii_in_end_user_id", message="PII in end user id"
                ),
            ).model_dump(by_alias=True),
        )

    receipt = erase_user(target, stores)
    return ErasureReceiptResponse(
        deleted=receipt.deleted,
        retained=[
            RetainedRecordResponse(
                what=item.what,
                why=item.why,
                untilWhen=item.until_when,
            )
            for item in receipt.retained
        ],
        failed=receipt.failed,
    )
