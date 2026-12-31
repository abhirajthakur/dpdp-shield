"""LLM port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class LLM(ABC):
    """Generic LLM interface.

    The port takes a generic ``prompt`` string so any feature can use it
    without changing the port. The pipeline decides whether to pass masked
    text.
    """

    @property
    def provider(self) -> str:
        """Provider name recorded in the audit trail."""
        return "unknown"

    @property
    def model(self) -> str:
        """Model name recorded in the audit trail."""
        return "unknown"

    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate a completion for ``prompt``."""
        raise NotImplementedError

    def generate_chat(self, messages: list[dict[str, str]], **kwargs) -> str:
        """Generate a completion for a OpenAI-style message list.

        Adapters that support native chat completions override this. The
        default flattens the conversation into one prompt and calls
        ``generate``.
        """
        prompt = "\n\n".join(
            f"{message.get('role', 'user')}: {message.get('content', '')}"
            for message in messages
        )
        return self.generate(prompt, **kwargs)

    @abstractmethod
    def generate_structured(self, prompt: str, schema: dict, **kwargs) -> dict:
        """Generate a structured (JSON) completion for ``prompt``."""
        raise NotImplementedError
