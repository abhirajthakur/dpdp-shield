"""Guard against regressions in dev-set PII recall per type."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

BASELINE_PATH = Path(__file__).resolve().parents[3] / "baselines" / "dev_recall.json"


class BaselineError(ValueError):
    """Raised when a stored recall baseline is missing or malformed."""


@dataclass(frozen=True)
class RecallRegression:
    """One PII type whose current recall is below baseline or missing."""

    kind: str
    baseline_recall: float | None
    current_recall: float | None


def load_recall_baseline(path: Path = BASELINE_PATH) -> dict[str, float]:
    """Load and validate per-type dev recall from ``path``."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise BaselineError(f"cannot read baseline file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise BaselineError(f"baseline file {path} is not valid JSON: {exc}") from exc

    if not isinstance(raw, dict):
        raise BaselineError("baseline must be a JSON object")
    if raw.get("set") != "dev":
        raise BaselineError("baseline set must be 'dev'")
    recall = raw.get("recall")
    if not isinstance(recall, dict) or not recall:
        raise BaselineError("baseline must contain a non-empty 'recall' object")

    parsed: dict[str, float] = {}
    for kind, value in recall.items():
        if not isinstance(kind, str) or not kind:
            raise BaselineError("baseline recall keys must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BaselineError(f"baseline recall for {kind!r} must be a number")
        score = float(value)
        if not 0.0 <= score <= 1.0:
            raise BaselineError(f"baseline recall for {kind!r} must be between 0 and 1")
        parsed[kind] = score
    return parsed


def _current_recall(results: dict[str, dict], kind: str) -> float | None:
    metrics = results.get(kind)
    if not isinstance(metrics, dict):
        return None
    recall = metrics.get("recall")
    if isinstance(recall, bool) or not isinstance(recall, (int, float)):
        return None
    return float(recall)


def find_recall_regressions(
    results: dict[str, dict],
    baseline: dict[str, float],
) -> list[RecallRegression]:
    """Return every PII type whose recall dropped or is missing."""
    regressions: list[RecallRegression] = []
    for kind in sorted(set(baseline) | set(results)):
        expected = baseline.get(kind)
        actual = _current_recall(results, kind)
        if expected is None or actual is None or actual < expected:
            regressions.append(
                RecallRegression(
                    kind=kind,
                    baseline_recall=expected,
                    current_recall=actual,
                )
            )
    return regressions
