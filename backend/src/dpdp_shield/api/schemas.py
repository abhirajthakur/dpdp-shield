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