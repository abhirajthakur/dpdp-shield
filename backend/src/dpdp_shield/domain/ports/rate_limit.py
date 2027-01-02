"""Rate limiter port (interface)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class RateLimiter(ABC):
    """Interface for an in-memory request rate limiter."""

    @abstractmethod
    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Record one attempt for ``key``.

        Returns ``(allowed, retry_after_seconds)``. When not allowed,
        ``retry_after_seconds`` is at least ``1``.
        """
        raise NotImplementedError
