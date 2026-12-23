"""Scoring script: prints recall and precision per PII type.

Usage:
    uv run python -m dpdp_shield.evals.run --set dev

No LLM or network calls are made. Predictions come from registered
detectors (empty for now) plus an optional local Presidio baseline.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dpdp_shield.core.config import settings
from dpdp_shield.domain.models import Span
from dpdp_shield.evals.metrics import PredSpan, evaluate_kind
from dpdp_shield.registry import build_detectors

BACKEND_DIR = Path(__file__).resolve().parents[3]
DEV_FILE = BACKEND_DIR / "data" / "dev" / "messages.jsonl"
REPORT_DIR = BACKEND_DIR / "reports"

KINDS = ("aadhaar", "pan", "phone", "upi", "bank", "email")


def load_gold(path: Path) -> list[dict]:
    messages: list[dict] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                messages.append(json.loads(line))
    return messages


def gold_spans(message: dict) -> list[Span]:
    return [
        Span(s["start"], s["end"], s["kind"], s["text"])
        for s in message.get("spans", [])
    ]


def predict_spans(text: str, detectors) -> list[PredSpan]:
    preds: list[PredSpan] = []
    for det in detectors:
        for s in det.detect(text):
            preds.append(PredSpan(s.start, s.end, s.kind))
    return preds


def main() -> None:
    parser = argparse.ArgumentParser(description="Score PII detection recall/precision")
    parser.add_argument("--set", default="dev", help="Dataset name (dev)")
    args = parser.parse_args()

    detectors = build_detectors(settings)
    messages = load_gold(DEV_FILE)

    # Precompute predictions once per message.
    message_preds = {msg["id"]: predict_spans(msg["text"], detectors) for msg in messages}

    results = {}
    for kind in sorted(KINDS):
        all_gold: list[Span] = []
        all_pred: list[PredSpan] = []
        for msg in messages:
            all_gold.extend([s for s in gold_spans(msg) if s.kind == kind])
            all_pred.extend([p for p in message_preds[msg["id"]] if p.kind == kind])
        m = evaluate_kind(all_gold, all_pred, kind)
        results[kind] = {
            "tp": m.tp,
            "fp": m.fp,
            "fn": m.fn,
            "precision": round(m.precision, 4),
            "recall": round(m.recall, 4),
            "f1": round(m.f1, 4),
        }

    # Print table.
    print(f"{'kind':<10} {'precision':>10} {'recall':>8} {'f1':>8} {'tp':>4} {'fp':>4} {'fn':>4}")
    for kind, r in results.items():
        print(
            f"{kind:<10} {r['precision']:>10} {r['recall']:>8} "
            f"{r['f1']:>8} {r['tp']:>4} {r['fp']:>4} {r['fn']:>4}"
        )

    # Save report.
    REPORT_DIR.mkdir(exist_ok=True)
    report = {"set": args.set, "results": results}
    report_path = REPORT_DIR / f"{args.set}_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"\nReport saved to {report_path}")


if __name__ == "__main__":
    main()
