"""Adapter registry.

Only this module creates concrete adapters. Detectors are registered here.
"""

from __future__ import annotations

from dpdp_shield.core.config import Settings
from dpdp_shield.domain.ports import Detector


def build_detectors(settings: Settings) -> list[Detector]:
    """Build the list of active detectors from settings.

    No PII detectors are implemented yet; this returns an empty list.
    """
    return []
