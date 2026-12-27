"""Dependency injection for the API.

Routes depend on these providers; providers build adapters via the registry.
The database session is yielded by core.database ``get_db`` and shared by
all stores in one request.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from dpdp_shield.core.config import Settings, get_settings
from dpdp_shield.core.database import get_db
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
    session: Annotated[Session, Depends(get_db)],
) -> Vault:
    return build_vault(settings, session)


def get_llm_client(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LLM:
    return build_llm(settings)


def get_audit_log_store(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> AuditLog:
    return build_audit_log(settings, session)


def get_erasure_store_list(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> list[ErasureStore]:
    return build_erasure_stores(settings, session)
