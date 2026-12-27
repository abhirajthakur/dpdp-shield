"""Adapter registry.

Only this module creates concrete adapters. Detectors are registered here.
"""

from __future__ import annotations

from typing import cast

from sqlalchemy.orm import Session

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.bank import BankDetector
from dpdp_shield.adapters.detectors.email import EmailDetector
from dpdp_shield.adapters.detectors.ifsc import IFSCDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.detectors.upi import UPIDetector
from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.adapters.llm.groq import GroqLLM
from dpdp_shield.adapters.stores.audit import PostgresAuditLog
from dpdp_shield.adapters.stores.vault import PostgresVault
from dpdp_shield.core.config import Settings
from dpdp_shield.domain.ports import LLM, AuditLog, Detector, ErasureStore, Vault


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


def build_vault(settings: Settings, session: Session) -> Vault:
    """Build the encrypted vault from settings and an injected DB session."""
    return PostgresVault(
        session=session,
        encryption_key=settings.vault_encryption_key,
    )


def build_llm(settings: Settings) -> LLM:
    """Build the LLM adapter from settings."""
    if settings.llm_provider == "groq":
        api_key = settings.groq_api_key
        model = settings.groq_model

        if not api_key or not api_key.strip():
            raise ValueError("GROQ_API_KEY is not configured.")

        if not model or not model.strip():
            raise ValueError("GROQ_MODEL is not configured.")

        return GroqLLM(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            base_url=settings.groq_base_url,
        )

    return FakeLLM()


def build_audit_log(settings: Settings, session: Session) -> AuditLog:
    """Build the audit log adapter from settings and an injected DB session."""
    return PostgresAuditLog(session=session)


def build_erasure_stores(settings: Settings, session: Session) -> list[ErasureStore]:
    """Build all stores that support erasure."""
    return [
        cast(ErasureStore, build_vault(settings, session)),
    ]
