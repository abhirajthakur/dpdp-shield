"""Domain ports (interfaces).

The domain layer imports no other project module and no FastAPI, Groq or Chroma.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import AuditEntry, Span


class Detector(ABC):
    """Interface for PII detectors.

    A detector scans text and returns the spans of PII it finds.
    """

    @abstractmethod
    def detect(self, text: str) -> list[Span]:
        """Return the list of PII spans found in ``text``."""
        raise NotImplementedError


class Vault(ABC):
    """Interface for the encrypted PII vault.

    Real PII values are stored encrypted at rest, scoped by ``user_id``.
    Tokens are the only values that leave the vault.
    """

    @abstractmethod
    def store(self, user_id: str, kind: str, value: str) -> str:
        """Encrypt and store ``value`` for ``user_id``, returning a token string.

        The token (e.g. ``<AADHAAR_1>``) is the only value that may leave this
        module.
        """
        raise NotImplementedError

    @abstractmethod
    def retrieve(self, user_id: str, token: str) -> str | None:
        """Return the original value for ``token`` owned by ``user_id``.

        Returns ``None`` if the token is unknown or belongs to a different user.
        """
        raise NotImplementedError

    @abstractmethod
    def delete_user(self, user_id: str) -> int:
        """Delete all vault entries for ``user_id``.

        Returns the number of entries deleted.
        """
        raise NotImplementedError


class LLM(ABC):
    """Generic LLM interface.

    The port takes a generic ``prompt`` string so any feature can use it
    without changing the port. The pipeline decides whether to pass masked
    text.
    """

    @abstractmethod
    def generate(self, prompt: str, **kwargs) -> str:
        """Generate a completion for ``prompt``."""
        raise NotImplementedError

    @abstractmethod
    def generate_structured(self, prompt: str, schema: dict, **kwargs) -> dict:
        """Generate a structured (JSON) completion for ``prompt``."""
        raise NotImplementedError


class AuditLog(ABC):
    """Interface for the audit log.

    Only masked text is recorded -- never raw PII. Every entry carries a
    ``user_id``.
    """

    @abstractmethod
    def append(self, entry: AuditEntry) -> None:
        """Append an audit entry."""
        raise NotImplementedError
