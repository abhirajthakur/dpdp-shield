"""Adapter registry.

Only this module creates concrete adapters. Detectors are registered here.
"""

from __future__ import annotations

from typing import cast

from dpdp_shield.adapters.detectors.aadhaar import AadhaarDetector
from dpdp_shield.adapters.detectors.bank import BankDetector
from dpdp_shield.adapters.detectors.email import EmailDetector
from dpdp_shield.adapters.detectors.ifsc import IFSCDetector
from dpdp_shield.adapters.detectors.pan import PANDetector
from dpdp_shield.adapters.detectors.phone import PhoneDetector
from dpdp_shield.adapters.detectors.upi import UPIDetector
from dpdp_shield.adapters.llm.fake import FakeLLM
from dpdp_shield.adapters.llm.groq import GroqLLM
from dpdp_shield.adapters.stores.audit import SQLiteAuditLog
from dpdp_shield.adapters.stores.chroma import ChromaStore
from dpdp_shield.adapters.stores.vault import SQLiteVault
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


def build_vault(settings: Settings) -> Vault:
    """Build the encrypted vault from settings."""
    return SQLiteVault(
        db_path=settings.vault_db_path,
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


def build_audit_log(settings: Settings) -> AuditLog:
    """Build the audit log adapter from settings."""
    return SQLiteAuditLog(db_path=settings.audit_db_path)


def build_chroma_store(settings: Settings) -> ErasureStore:
    """Build the Chroma vector store from settings."""
    return ChromaStore(path=settings.chroma_db_path)


def build_erasure_stores(settings: Settings) -> list[ErasureStore]:
    """Build all stores that support erasure."""
    return [
        cast(ErasureStore, build_vault(settings)),
        build_chroma_store(settings),
    ]
