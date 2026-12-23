"""Domain ports (interfaces).

The domain layer imports no other project module and no FastAPI, Groq or Chroma.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from dpdp_shield.domain.models import Span


class Detector(ABC):
    """Interface for PII detectors.

    A detector scans text and returns the spans of PII it finds.
    """

    @abstractmethod
    def detect(self, text: str) -> list[Span]:
        """Return the list of PII spans found in ``text``."""
        raise NotImplementedError
