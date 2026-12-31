"""Chat and OpenAI-compatible completions schemas."""

from __future__ import annotations

from pydantic import BaseModel

from dpdp_shield.api.schemas.base import BaseSchema


class ChatRequest(BaseSchema):
    end_user_id: str | None = None
    message: str | None = None
    purpose: str | None = None
    consent_ref: str | None = None


class ChatResponse(BaseSchema):
    reply: str
    decision: str
    tokensCount: int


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
