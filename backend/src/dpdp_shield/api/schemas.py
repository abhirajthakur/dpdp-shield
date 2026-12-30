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


class SignupRequest(BaseModel):
    email: str = Field(alias="email")
    password: str = Field(alias="password")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class SignupResponse(BaseModel):
    userId: str = Field(alias="userId")
    email: str = Field(alias="email")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class SigninRequest(BaseModel):
    email: str = Field(alias="email")
    password: str = Field(alias="password")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class SigninResponse(BaseModel):
    userId: str = Field(alias="userId")
    email: str = Field(alias="email")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class UserResponse(BaseModel):
    userId: str = Field(alias="userId")
    email: str = Field(alias="email")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ApiKeyInfo(BaseModel):
    apiKeyId: str = Field(alias="apiKeyId")
    name: str = Field(alias="name")
    createdAt: str = Field(alias="createdAt")
    revokedAt: str | None = Field(alias="revokedAt")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(alias="name")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ApiKeyCreateResponse(BaseModel):
    apiKeyId: str = Field(alias="apiKeyId")
    apiKey: str = Field(alias="apiKey")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ApiKeyListResponse(BaseModel):
    keys: list[ApiKeyInfo] = Field(alias="keys")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class RevokeApiKeyRequest(BaseModel):
    keyId: str = Field(alias="keyId")

    model_config = {
        "alias_generator": camel_case_alias,
        "populate_by_name": True,
    }


class ChatRequest(BaseModel):
    end_user_id: str | None = Field(default=None, alias="endUserId")
    message: str | None = Field(default=None, alias="message")
    purpose: str | None = Field(default=None, alias="purpose")
    consent_ref: str | None = Field(default=None, alias="consentRef")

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


class ChatCompletionMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatCompletionMessage]


class ChatCompletionChoice(BaseModel):
    index: int = 0
    message: ChatCompletionMessage
    finish_reason: str = "stop"


class ChatCompletionUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatCompletionResponse(BaseModel):
    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatCompletionChoice]
    usage: ChatCompletionUsage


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
