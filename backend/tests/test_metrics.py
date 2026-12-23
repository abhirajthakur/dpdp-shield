"""Tests for evaluation metrics using small hand-checked examples."""

from dpdp_shield.domain.models import Span
from dpdp_shield.evals.metrics import PredSpan, evaluate_kind, iou


def test_iou_identical():
    assert iou(0, 5, 0, 5) == 1.0


def test_iou_no_overlap():
    assert iou(0, 5, 10, 15) == 0.0


def test_iou_partial():
    # [0,10) and [8,14): intersection=2, union=10+6-2=14 -> 1/7
    assert iou(0, 10, 8, 14) == 2 / 14


def test_exact_match():
    gold = [Span(0, 5, "aadhaar", "12345")]
    pred = [PredSpan(0, 5, "aadhaar")]
    m = evaluate_kind(gold, pred, "aadhaar")
    assert m.tp == 1 and m.fp == 0 and m.fn == 0
    assert m.precision == 1.0 and m.recall == 1.0 and m.f1 == 1.0


def test_no_predictions():
    gold = [Span(0, 5, "phone", "12345")]
    m = evaluate_kind(gold, [], "phone")
    assert m.tp == 0 and m.fp == 0 and m.fn == 1
    assert m.precision == 0.0 and m.recall == 0.0


def test_no_gold():
    pred = [PredSpan(0, 5, "phone")]
    m = evaluate_kind([], pred, "phone")
    assert m.tp == 0 and m.fp == 1 and m.fn == 0
    assert m.precision == 0.0 and m.recall == 0.0


def test_wrong_kind_no_match():
    gold = [Span(0, 5, "aadhaar", "12345")]
    pred = [PredSpan(0, 5, "pan")]
    # When scored as "aadhaar", the pan prediction is ignored.
    m = evaluate_kind(gold, pred, "aadhaar")
    assert m.tp == 0 and m.fp == 0 and m.fn == 1


def test_partial_overlap_below_threshold():
    gold = [Span(0, 10, "phone", "1234567890")]
    pred = [PredSpan(8, 14, "phone")]  # IoU = 2/14 < 0.5
    m = evaluate_kind(gold, pred, "phone")
    assert m.tp == 0 and m.fp == 1 and m.fn == 1
    assert m.precision == 0.0 and m.recall == 0.0


def test_partial_overlap_above_threshold():
    gold = [Span(0, 10, "phone", "1234567890")]
    pred = [PredSpan(5, 15, "phone")]  # IoU = 5/15 = 0.333 < 0.5 -> no match
    m = evaluate_kind(gold, pred, "phone", threshold=0.3)
    assert m.tp == 1 and m.fp == 0 and m.fn == 0


def test_trap_predictions_are_fp():
    gold: list[Span] = []
    pred = [PredSpan(0, 5, "phone"), PredSpan(6, 11, "upi")]
    m = evaluate_kind(gold, pred, "phone")
    assert m.tp == 0 and m.fp == 1 and m.fn == 0
    assert m.precision == 0.0 and m.recall == 0.0
