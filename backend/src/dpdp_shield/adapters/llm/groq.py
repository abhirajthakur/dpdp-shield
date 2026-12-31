"""Groq LLM adapter (OpenAI-compatible API).

Uses ``httpx`` (already a project dependency) to call Groq's API directly,
avoiding an additional ``openai`` package dependency.
"""

from __future__ import annotations

import json

import httpx

from dpdp_shield.domain.ports import LLM


class GroqLLM(LLM):
    """LLM backed by Groq's OpenAI-compatible API.

    No confidence thresholds or entity-type restrictions are applied --
    Presidio-style defaults are not weakened here because this is a
    generative model, not an analyzer.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.groq.com/openai/v1",
        timeout: float = 30.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    @property
    def provider(self) -> str:
        return "groq"

    @property
    def model(self) -> str:
        return self._model

    def generate(self, prompt: str, **kwargs) -> str:
        return self.generate_chat([{"role": "user", "content": prompt}], **kwargs)

    def generate_chat(self, messages: list[dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": kwargs.get("temperature", 0.3),
            "max_tokens": kwargs.get("max_tokens", 512),
        }
        response = httpx.post(
            f"{self._base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self._timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def generate_structured(self, prompt: str, schema: dict, **kwargs) -> dict:
        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "system",
                    "content": f"Return valid JSON matching this schema: {json.dumps(schema)}",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": kwargs.get("temperature", 0.3),
            "max_tokens": kwargs.get("max_tokens", 512),
            "response_format": {"type": "json_object"},
        }
        response = httpx.post(
            f"{self._base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self._timeout,
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return json.loads(content)
