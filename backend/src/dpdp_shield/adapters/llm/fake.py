"""Fake LLM for tests. Returns canned responses with no network calls."""

from __future__ import annotations

from dpdp_shield.domain.ports import LLM


class FakeLLM(LLM):
    """An LLM that returns canned responses for testing.

    By default it echoes the prompt back with a prefix. You can set
    ``response`` to a fixed string to return regardless of input.
    """

    def __init__(self, response: str | None = None) -> None:
        self._response = response
        self.calls: list[str] = []

    @property
    def provider(self) -> str:
        return "fake"

    @property
    def model(self) -> str:
        return "fake"

    def generate(self, prompt: str, **kwargs) -> str:
        self.calls.append(prompt)
        if self._response is not None:
            return self._response
        return f"FakeLLM response to: {prompt[:60]}..."

    def generate_structured(self, prompt: str, schema: dict, **kwargs) -> dict:
        self.calls.append(prompt)
        return {"fake": True, "prompt_preview": prompt[:60]}
