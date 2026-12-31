"""API key management schemas."""

from __future__ import annotations

from dpdp_shield.api.schemas.base import BaseSchema


class ApiKeyInfo(BaseSchema):
    apiKeyId: str
    name: str
    createdAt: str
    revokedAt: str | None


class ApiKeyCreateRequest(BaseSchema):
    name: str


class ApiKeyCreateResponse(BaseSchema):
    apiKeyId: str
    apiKey: str


class ApiKeyListResponse(BaseSchema):
    keys: list[ApiKeyInfo]


class RevokeApiKeyRequest(BaseSchema):
    keyId: str
