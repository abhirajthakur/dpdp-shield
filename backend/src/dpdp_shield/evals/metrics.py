"""Evaluation metrics: recall and precision per PII type.

Spans are matched per PII kind using intersection-over-union (IoU) >= 0.5,
greedy by highest IoU, each span matched at most once.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from dpdp_shield.domain.models import Span


@dataclass(frozen=True)
class PredSpan:
    """A predicted span produced by a detector."""

    start: int
    end: int
    kind: str


@dataclass
class KindMetrics:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        denom = self.tp + self.fp
        return self.tp / denom if denom else 0.0

    @property
    def recall(self) -> float:
        denom = self.tp + self.fn
        return self.tp / denom if denom else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        denom = p + r
        return 2 * p * r / denom if denom else 0.0


def iou(a_start: int, a_end: int, b_start: int, b_end: int) -> float:
    """Intersection-over-union of two spans [start, end)."""
    intersection = max(0, min(a_end, b_end) - max(a_start, b_start))
    union = (a_end - a_start) + (b_end - b_start) - intersection
    if union <= 0:
        return 0.0
    return intersection / union


def evaluate_kind(
    gold: Sequence[Span],
    pred: Sequence[PredSpan],
    kind: str,
    threshold: float = 0.5,
) -> KindMetrics:
    """Evaluate one PII kind.

    ``gold`` and ``pred`` may span multiple kinds; only spans matching
    ``kind`` are considered.
    """
    gold_k = [g for g in gold if g.kind == kind]
    pred_k = [p for p in pred if p.kind == kind]

    matched_gold = [False] * len(gold_k)
    matched_pred = [False] * len(pred_k)

    pairs = []
    for gi, g in enumerate(gold_k):
        for pi, p in enumerate(pred_k):
            score = iou(g.start, g.end, p.start, p.end)
            if score >= threshold:
                pairs.append((score, gi, pi))

    # Greedy by highest IoU; each span matched at most once.
    pairs.sort(reverse=True, key=lambda x: x[0])
    for _, gi, pi in pairs:
        if not matched_gold[gi] and not matched_pred[pi]:
            matched_gold[gi] = True
            matched_pred[pi] = True

    tp = sum(matched_pred)
    fp = sum(1 for m in matched_pred if not m)
    fn = sum(1 for m in matched_gold if not m)
    return KindMetrics(tp=tp, fp=fp, fn=fn)
