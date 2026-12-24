"""Adapter registry.

Only this module creates concrete adapters. Detectors are registered here.
"""

from __future__ import annotations

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.bank import BankDetector
from dpdp_shield.adapters.detectors.email import EmailDetector
from dpdp_shield.adapters.detectors.ifsc import IFSCDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.detectors.upi import UPIDetector
from dpdp_shield.adapters.stores.vault import SQLiteVault
from dpdp_shield.core.config import Settings
from dpdp_shield.domain.ports import Detector, Vault


def build_detectors(settings: Settings) -> list[Detector]:
    """Build the list of active detectors from settings."""
    return [
        AadhaarDetector(),
        PANDetector(),
        PhoneDetector(),
        UPIDetector(),
        EmailDetector(),
        BankDetector(),
        IFSCDetector(),
    ]


def build_vault(settings: Settings) -> Vault:
    """Build the encrypted vault from settings."""
    return SQLiteVault(
        db_path=settings.vault_db_path,
        encryption_key=settings.vault_encryption_key,
    )
