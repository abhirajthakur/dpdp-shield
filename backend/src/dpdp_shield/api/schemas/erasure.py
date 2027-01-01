"""Erasure receipt response schemas."""

from __future__ import annotations

from dpdp_shield.api.schemas.base import BaseSchema


class RetainedRecordResponse(BaseSchema):
    what: str
    why: str
    untilWhen: str


class ErasureReceiptResponse(BaseSchema):
    deleted: list[str]
    retained: list[RetainedRecordResponse]
    failed: list[str]
