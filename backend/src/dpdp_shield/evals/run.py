"""Scoring script: prints recall and precision per PII type.

Usage:
    uv run python -m dpdp_shield.evals.run --set dev
    uv run python -m dpdp_shield.evals.run --set dev --baseline presidio

No LLM or network calls are made. Predictions come from registered
detectors ("ours") plus an optional local Presidio baseline.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dpdp_shield.core.config import settings
from dpdp_shield.domain.models import Span
from dpdp_shield.evals.metrics import PredSpan, evaluate_kind
from dpdp_shield.evals.presidio import analyze, is_available
from dpdp_shield.evals.recall_guard import (
    BASELINE_PATH,
    BaselineError,
    find_recall_regressions,
    load_recall_baseline,
)
from dpdp_shield.registry import build_detectors

BACKEND_DIR = Path(__file__).resolve().parents[3]
DEV_FILE = BACKEND_DIR / "data" / "dev" / "messages.jsonl"
REPORT_DIR = BACKEND_DIR / "reports"

KINDS = ("aadhaar", "pan", "phone", "upi", "bank", "email")

# Map Presidio entity types to our PII kinds. Presidio only natively covers
# a subset of our kinds; anything unmapped is ignored for baseline scoring.
PRESIDIO_KIND_MAP = {
    "PHONE_NUMBER": "phone",
    "EMAIL_ADDRESS": "email",
}

REPORT_DIR.mkdir(parents=True, exist_ok=True)


def load_gold(path: Path) -> list[dict]:
    messages: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                messages.append(json.loads(line))
    return messages


def gold_spans(message: dict) -> list[Span]:
    return [Span(s["start"], s["end"], s["kind"], s["text"]) for s in message.get("spans", [])]


def predict_spans(text: str, detectors) -> list[PredSpan]:
    preds: list[PredSpan] = []
    for det in detectors:
        for s in det.detect(text):
            preds.append(PredSpan(s.start, s.end, s.kind))
    return preds


def presidio_spans(text: str) -> list[PredSpan]:
    """Run the local Presidio baseline on ``text``."""
    preds: list[PredSpan] = []
    for s in analyze(text):
        kind = PRESIDIO_KIND_MAP.get(s.kind.upper())
        if kind is None:
            continue
        preds.append(PredSpan(s.start, s.end, kind))
    return preds


def evaluate_predictions(messages: list[dict], predict_fn) -> dict[str, dict]:
    """Compute per-kind metrics for a prediction function."""
    results: dict[str, dict] = {}
    for kind in sorted(KINDS):
        all_gold: list[Span] = []
        all_pred: list[PredSpan] = []
        for msg in messages:
            all_gold.extend([s for s in gold_spans(msg) if s.kind == kind])
            all_pred.extend([p for p in predict_fn(msg["text"]) if p.kind == kind])
        m = evaluate_kind(all_gold, all_pred, kind)
        results[kind] = {
            "tp": m.tp,
            "fp": m.fp,
            "fn": m.fn,
            "precision": round(m.precision, 4),
            "recall": round(m.recall, 4),
            "f1": round(m.f1, 4),
        }
    return results


def print_table(title: str, results: dict[str, dict]) -> None:
    print(f"\n{title}")
    print(f"{'kind':<10} {'precision':>10} {'recall':>8} {'f1':>8} {'tp':>4} {'fp':>4} {'fn':>4}")
    for kind, r in results.items():
        print(
            f"{kind:<10} {r['precision']:>10} {r['recall']:>8} "
            f"{r['f1']:>8} {r['tp']:>4} {r['fp']:>4} {r['fn']:>4}"
        )


def check_dev_recall(results: dict[str, dict], baseline_path: Path) -> int:
    """Compare per-type dev recall with a stored baseline; return exit code."""
    try:
        baseline = load_recall_baseline(baseline_path)
    except BaselineError as exc:
        print(f"\nRecall check failed: {exc}")
        return 1

    regressions = find_recall_regressions(results, baseline)
    print("\nDev recall baseline check")
    print(f"{'kind':<10} {'baseline':>10} {'current':>10} {'status':>10}")
    for kind in sorted(set(baseline) | set(results)):
        expected = baseline.get(kind)
        current = results.get(kind, {}).get("recall")
        if expected is None or current is None or current < expected:
            status = "FAIL"
        else:
            status = "ok"
        expected_text = f"{expected:.4f}" if expected is not None else "missing"
        current_text = f"{current:.4f}" if current is not None else "missing"
        print(f"{kind:<10} {expected_text:>10} {current_text:>10} {status:>10}")

    if regressions:
        failed = ", ".join(
            f"{item.kind} "
            f"(baseline={item.baseline_recall}, current={item.current_recall})"
            for item in regressions
        )
        print(f"\nRecall regression detected: {failed}")
        return 1

    print("\nRecall check passed: no PII type dropped below baseline.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Score PII detection recall/precision")
    parser.add_argument("--set", default="dev", help="Dataset name (dev)")
    parser.add_argument(
        "--baseline",
        choices=["presidio"],
        help="Optional local baseline to also score",
    )
    parser.add_argument(
        "--check-recall",
        action="store_true",
        help="Fail if any dev PII type recall drops below the stored baseline",
    )
    parser.add_argument(
        "--baseline-file",
        type=Path,
        default=BASELINE_PATH,
        help="Path to the stored dev recall baseline JSON",
    )
    args = parser.parse_args()
    if args.check_recall and args.set != "dev":
        parser.error("--check-recall only supports --set dev")

    detectors = build_detectors(settings)
    messages = load_gold(DEV_FILE)

    report: dict = {"set": args.set}

    # Ours (registered detectors).
    ours = evaluate_predictions(messages, lambda text: predict_spans(text, detectors))
    report["results"] = ours
    print_table("Ours (registered detectors)", ours)

    # Optional baseline.
    if args.baseline == "presidio":
        if not is_available():
            print("\nPresidio not installed; skipping baseline.")
        else:
            base = evaluate_predictions(messages, presidio_spans)
            report["baseline"] = base
            print_table("Baseline (Presidio)", base)

    # Save report.
    report_path = REPORT_DIR / f"{args.set}_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nReport saved to {report_path}")

    if args.check_recall:
        exit_code = check_dev_recall(ours, args.baseline_file)
        if exit_code:
            raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
