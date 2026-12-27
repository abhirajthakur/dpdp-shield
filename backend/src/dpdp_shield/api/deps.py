"""Dependency injection for the API.

Routes depend on these providers; providers build adapters via the registry.
"""

from typing import Annotated

from fastapi import Depends

from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.domain.ports import LLM, AuditLog, Detector, ErasureStore, Vault
from dpdp_shield.registry import (
    build_audit_log,
    build_detectors,
    build_erasure_stores,
    build_llm,
    build_vault,
)


def get_detector_list(
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[Detector]:
    return build_detectors(settings)


def get_vault_store(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Vault:
    return build_vault(settings)


def get_llm_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLM:
    return build_llm(settings)


def get_audit_log_store(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuditLog:
    return build_audit_log(settings)


def get_erasure_store_list(
    settings: Annotated[Settings, Depends(get_settings)],
) -> list[ErasureStore]:
    return build_erasure_stores(settings)
