"""Presidio baseline adapter (optional, local only — no network calls).

Microsoft Presidio runs entirely locally. It is imported lazily and
degrades gracefully when not installed so the scoring script works without
it.
"""

from __future__ import annotations

try:  # pragma: no cover - presidio is an optional dependency
    from presidio_analyzer import AnalyzerEngine  # type: ignore

    _AVAILABLE = True
except ImportError:  # pragma: no cover - presidio not installed
    _AVAILABLE = False
    AnalyzerEngine = None  # type: ignore

from dpdp_shield.domain.models import Span

# Lazily-loaded singleton so the spaCy model is loaded once, not per message.
_ANALYZER: AnalyzerEngine | None = None


def _get_analyzer():
    global _ANALYZER
    if _ANALYZER is None:
        _ANALYZER = AnalyzerEngine()
    return _ANALYZER


def is_available() -> bool:
    """Return True if the presidio_analyzer package is importable."""
    return _AVAILABLE


def analyze(text: str) -> list[Span]:
    """Run Presidio on ``text`` and return detected spans.

    Returns an empty list when Presidio is not installed.
    """
    if not _AVAILABLE:
        return []
    analyzer = _get_analyzer()
    results = analyzer.analyze(text=text, language="en")
    spans: list[Span] = []
    for r in results:
        spans.append(
            Span(r.start, r.end, r.entity_type.lower(), text[r.start : r.end])
        )
    return spans
