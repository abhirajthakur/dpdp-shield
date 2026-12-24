"""Tests for the Presidio baseline side-by-side comparison.

Verifies the scoring script saves a report containing both our detectors'
results and the Presidio baseline results, using the same data and scoring.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPORT_FILE = BACKEND_DIR / "reports" / "dev_report.json"


def _load_report() -> dict:
    with open(REPORT_FILE, encoding="utf-8") as f:
        return json.load(f)


def _run_eval_with_baseline():
    """Invoke the eval CLI with --baseline presidio via sys.argv."""
    from dpdp_shield.evals.run import main

    old_argv = sys.argv
    sys.argv = ["dpdp_shield.evals.run", "--set", "dev", "--baseline", "presidio"]
    try:
        main()
    finally:
        sys.argv = old_argv


def test_report_saved_after_eval_run():
    """Run the eval CLI in-process and confirm a side-by-side report is saved."""
    _run_eval_with_baseline()

    assert REPORT_FILE.exists()
    report = _load_report()
    assert report["set"] == "dev"
    assert "results" in report, "report must include our detectors' results"
    assert "baseline" in report, "report must include presidio baseline results"


def test_report_structure_valid():
    report = _load_report()

    # Same KINDS for both ours and baseline.
    expected_kinds = {
        "aadhaar",
        "pan",
        "phone",
        "upi",
        "bank",
        "email",
    }
    assert set(report["results"].keys()) == expected_kinds

    for kind, metrics in report["results"].items():
        assert metrics["tp"] + metrics["fn"] > 0, f"{kind}: gold count must be > 0"
        assert 0.0 <= metrics["precision"] <= 1.0
        assert 0.0 <= metrics["recall"] <= 1.0
        assert 0.0 <= metrics["f1"] <= 1.0

    # Baseline should cover at least phone and email natively.
    baseline = report["baseline"]
    assert "phone" in baseline
    assert "email" in baseline


def test_presidio_only_maps_native_entities():
    """Presidio only maps PHONE_NUMBER and EMAIL_ADDRESS; nothing else inflated."""
    from dpdp_shield.evals.run import PRESIDIO_KIND_MAP

    # Only native Presidio coverage is mapped; no entity inflation.
    assert PRESIDIO_KIND_MAP == {"PHONE_NUMBER": "phone", "EMAIL_ADDRESS": "email"}
    assert "aadhaar" not in PRESIDIO_KIND_MAP
    assert "pan" not in PRESIDIO_KIND_MAP
    assert "upi" not in PRESIDIO_KIND_MAP
    assert "bank" not in PRESIDIO_KIND_MAP


def test_presidio_defaults_not_weakened():
    """Presidio AnalyzerEngine is constructed with default args (no threshold override)."""
    from dpdp_shield.evals import presidio

    if not presidio.is_available():
        pytest.skip("presidio not installed")

    with mock.patch.object(presidio.AnalyzerEngine, "analyze") as mock_analyze:
        mock_analyze.return_value = []
        presidio.analyze("test user@example.com phone 9876543210")
        _, kwargs = mock_analyze.call_args
        # language set, but no confidence_threshold / entity_types restriction.
        assert kwargs.get("language") == "en"
        assert "confidence_threshold" not in kwargs
        assert "entity_types" not in kwargs
