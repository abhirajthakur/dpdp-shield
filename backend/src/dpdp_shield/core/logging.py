"""JSON application logging with request IDs.

App logs are operational: event names, timings, status codes and safe error
codes only. They never include message text, request bodies, query strings,
raw PII, API keys or exception messages.
"""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import datetime, timezone

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_APP_LOGGER = "dpdp_shield"


class JsonFormatter(logging.Formatter):
    """Render one log record as one JSON object."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "event": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id is not None:
            payload["requestId"] = request_id
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        return json.dumps(payload, separators=(",", ":"), default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure the app logger with one JSON stdout handler."""
    logger = logging.getLogger(_APP_LOGGER)
    logger.disabled = False
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    if not any(getattr(handler, "_dpdp_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        handler._dpdp_json = True  # type: ignore[attr-defined]
        logger.addHandler(handler)


def log_event(event: str, *, level: int = logging.INFO, **fields: object) -> None:
    """Emit one structured application log event."""
    logging.getLogger(_APP_LOGGER).log(level, event, extra={"fields": fields})
