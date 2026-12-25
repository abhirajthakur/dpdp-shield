"""Evals routes: GET /evals/latest.

Reads the latest dev-set evaluation report saved by the scoring script
(backend/reports/dev_report.json) and returns per-PII-type scores,
misses (FN) and false alarms (FP).

Dev set only -- no held-out data is exposed here.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter

from dpdp_shield.api.schemas import EvalsResponse

router = APIRouter(prefix="/evals", tags=["evals"])

BACKEND_DIR = Path(__file__).resolve().parents[3]
REPORT_FILE = BACKEND_DIR / "reports" / "dev_report.json"


@router.get("/latest", response_model=EvalsResponse)
def get_evals_latest() -> EvalsResponse:
    """Return the latest dev-set evaluation results."""
    if not REPORT_FILE.exists():
        # Return an empty but valid structure when no report exists yet.
        return EvalsResponse(
            set="dev",
            results={},
        )

    with open(REPORT_FILE, encoding="utf-8") as f:
        report = json.load(f)

    results: dict[str, dict] = report.get("results", {})
    return EvalsResponse(
        set=report.get("set", "dev"),
        results=results,
    )
