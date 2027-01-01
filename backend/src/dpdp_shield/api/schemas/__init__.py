"""Pydantic schemas for the API.

Error models are defined here because every route uses them. Feature-specific
schemas live in their own modules and are re-exported below for convenience.
"""

from __future__ import annotations

from pydantic import BaseModel

from dpdp_shield.api.schemas.api_keys import (
    ApiKeyCreateRequest,
    ApiKeyCreateResponse,
    ApiKeyInfo,
    ApiKeyListResponse,
    RevokeApiKeyRequest,
)
from dpdp_shield.api.schemas.audit import AuditEntryResponse
from dpdp_shield.api.schemas.auth import (
    SigninRequest,
    SigninResponse,
    SignupRequest,
    SignupResponse,
    UserResponse,
)
from dpdp_shield.api.schemas.chat import (
    ChatCompletionChoice,
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionUsage,
    ChatRequest,
    ChatResponse,
    MaskedSpanResponse,
)
from dpdp_shield.api.schemas.erasure import ErasureReceiptResponse, RetainedRecordResponse


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


__all__ = [
    "ApiKeyCreateRequest",
    "ApiKeyCreateResponse",
    "ApiKeyInfo",
    "ApiKeyListResponse",
    "AuditEntryResponse",
    "ChatCompletionChoice",
    "ChatCompletionMessage",
    "ChatCompletionRequest",
    "ChatCompletionResponse",
    "ChatCompletionUsage",
    "ChatRequest",
    "ChatResponse",
    "ErasureReceiptResponse",
    "ErrorDetail",
    "ErrorResponse",
    "MaskedSpanResponse",
    "RetainedRecordResponse",
    "RevokeApiKeyRequest",
    "SigninRequest",
    "SigninResponse",
    "SignupRequest",
    "SignupResponse",
    "UserResponse",
]
