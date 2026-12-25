"""Pydantic schemas for the API with camelCase aliases."""

from __future__ import annotations

from pydantic import BaseModel, Field


def camel_case_alias(field_name: str) -> str:
    """Convert snake_case to camelCase for Pydantic v2 aliases."""
    parts = field_name.split("_")
    return parts[0] + "".join(p.title() for p in parts[1:])


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ChatRequest(BaseModel):
    userId: str = Field(alias="userId")
    message: str = Field(alias="message")
    purpose: str = Field(alias="purpose")
    consentRef: str = Field(alias="consentRef")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ChatResponse(BaseModel):
    reply: str = Field(alias="reply")
    decision: str = Field(alias="decision")
    tokensCount: int = Field(alias="tokensCount")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class HealthResponse(BaseModel):
    status: str = Field(alias="status")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class AuditEntryResponse(BaseModel):
    userId: str = Field(alias="userId")
    purpose: str = Field(alias="purpose")
    consentRef: str = Field(alias="consentRef")
    maskedText: str = Field(alias="maskedText")
    tokensCount: int = Field(alias="tokensCount")
    timestamp: str = Field(alias="timestamp")
    decision: str = Field(alias="decision")
    reason: str = Field(alias="reason")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class EvalResult(BaseModel):
    tp: int = Field(alias="tp")
    fp: int = Field(alias="fp")
    fn: int = Field(alias="fn")
    precision: float = Field(alias="precision")
    recall: float = Field(alias="recall")
    f1: float = Field(alias="f1")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class EvalsResponse(BaseModel):
    set: str = Field(alias="set")
    results: dict[str, EvalResult] = Field(alias="results")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ErasureReceiptResponse(BaseModel):
    deleted: list[str] = Field(alias="deleted")
    retained: list[dict] = Field(alias="retained")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class UserDataResponse(BaseModel):
    userId: str = Field(alias="userId")
    data: list[dict] = Field(alias="data")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }
