"""Chat and OpenAI-compatible completions schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, StrictStr, field_validator

from dpdp_shield.api.schemas.base import BaseSchema


class ChatRequest(BaseSchema):
    end_user_id: str | None = None
    message: str | None = None
    purpose: str | None = None
    consent_ref: str | None = None


class MaskedSpanResponse(BaseSchema):
    """One masked PII span with UTF-16 code-unit offsets in the original message."""

    start: int
    end: int
    kind: str
    token: str


class ChatResponse(BaseSchema):
    reply: str
    decision: str
    tokensCount: int
    maskingMs: float
    spans: list[MaskedSpanResponse]


class ChatCompletionMessage(BaseModel):
    """Text-only OpenAI chat message. Unsupported message fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    role: StrictStr
    content: StrictStr


class ChatCompletionRequest(BaseModel):
    """Text-only OpenAI chat request. Streaming and extra fields are rejected."""

    model_config = ConfigDict(extra="forbid")

    model: StrictStr
    messages: list[ChatCompletionMessage]
    stream: bool = False

    @field_validator("stream")
    @classmethod
    def _reject_streaming(cls, value: bool) -> bool:
        if value:
            raise ValueError("streaming is not supported")
        return value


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
