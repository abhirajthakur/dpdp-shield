"""Tests for the dev recall baseline guard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from dpdp_shield.evals import run
from dpdp_shield.evals.recall_guard import (
    BASELINE_PATH,
    BaselineError,
    find_recall_regressions,
    load_recall_baseline,
)

KINDS = ("aadhaar", "bank", "email", "pan", "phone", "upi")


def _results(recall: float = 1.0) -> dict[str, dict]:
    return {kind: {"recall": recall} for kind in KINDS}


def _write_baseline(path: Path, recall: dict[str, float]) -> Path:
    path.write_text(
        json.dumps({"set": "dev", "recall": recall}),
        encoding="utf-8",
    )
    return path


def test_tracked_baseline_contains_every_dev_recall_type():
    baseline = load_recall_baseline(BASELINE_PATH)

    assert set(baseline) == set(KINDS)
    for value in baseline.values():
        assert 0.0 <= value <= 1.0


def test_matching_or_improved_recall_passes():
    baseline = {kind: 0.9 for kind in KINDS}
    results = _results(0.95)

    assert find_recall_regressions(results, baseline) == []


def test_drop_in_any_type_is_reported():
    baseline = {kind: 1.0 for kind in KINDS}
    results = _results()
    results["pan"]["recall"] = 0.9643

    regressions = find_recall_regressions(results, baseline)

    assert len(regressions) == 1
    assert regressions[0].kind == "pan"
    assert regressions[0].baseline_recall == 1.0
    assert regressions[0].current_recall == 0.9643


def test_missing_or_new_type_is_reported():
    baseline = {kind: 1.0 for kind in KINDS}
    results = _results()
    del results["upi"]
    results["ifsc"] = {"recall": 1.0}

    regressions = {item.kind: item for item in find_recall_regressions(results, baseline)}

    assert set(regressions) == {"ifsc", "upi"}
    assert regressions["upi"].current_recall is None
    assert regressions["ifsc"].baseline_recall is None


@pytest.mark.parametrize(
    "payload",
    [
        "{not-json",
        json.dumps([]),
        json.dumps({"set": "heldout", "recall": {"phone": 1.0}}),
        json.dumps({"set": "dev"}),
        json.dumps({"set": "dev", "recall": {}}),
        json.dumps({"set": "dev", "recall": {"phone": "1.0"}}),
        json.dumps({"set": "dev", "recall": {"phone": True}}),
        json.dumps({"set": "dev", "recall": {"phone": 1.1}}),
    ],
)
def test_malformed_baseline_fails_closed(tmp_path: Path, payload: str):
    path = tmp_path / "baseline.json"
    path.write_text(payload, encoding="utf-8")

    with pytest.raises(BaselineError):
        load_recall_baseline(path)


def test_missing_baseline_file_fails_closed(tmp_path: Path):
    with pytest.raises(BaselineError):
        load_recall_baseline(tmp_path / "missing.json")


def test_cli_passes_with_tracked_baseline(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(run, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "dpdp_shield.evals.run",
            "--set",
            "dev",
            "--check-recall",
            "--baseline-file",
            str(BASELINE_PATH),
        ],
    )

    run.main()  # raises SystemExit only on failure


def test_cli_fails_when_a_baseline_type_is_missing(monkeypatch, tmp_path: Path, capsys):
    baseline_path = _write_baseline(
        tmp_path / "baseline.json",
        {kind: 1.0 for kind in KINDS if kind != "email"},
    )
    monkeypatch.setattr(run, "REPORT_DIR", tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "dpdp_shield.evals.run",
            "--set",
            "dev",
            "--check-recall",
            "--baseline-file",
            str(baseline_path),
        ],
    )

    with pytest.raises(SystemExit) as exc:
        run.main()

    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert "Recall regression detected" in output
    assert "email" in output
