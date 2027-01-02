"""Adapter registry.

Only this module creates concrete adapters. Detectors are registered here.
"""

from __future__ import annotations

import uuid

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
from dpdp_shield.adapters.rate_limit import InMemoryRateLimiter
from dpdp_shield.adapters.security.passwords import Argon2PasswordHasher
from dpdp_shield.adapters.stores.api_keys import PostgresApiKeyStore
from dpdp_shield.adapters.stores.audit import PostgresAuditLog
from dpdp_shield.adapters.stores.erasure import PostgresErasureStore
from dpdp_shield.adapters.stores.sessions import PostgresSessionStore
from dpdp_shield.adapters.stores.users import PostgresUserStore
from dpdp_shield.core.config import Settings
from dpdp_shield.domain.ports import (
    LLM,
    ApiKeyStore,
    AuditLog,
    Detector,
    ErasureStore,
    PasswordHasher,
    RateLimiter,
    SessionStore,
    UserStore,
)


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


def build_audit_log(
    settings: Settings,
    session: Session,
    api_key_id: uuid.UUID,
    owner_user_id: uuid.UUID,
) -> AuditLog:
    """Build the audit log for one key/owner with an injected DB session."""
    return PostgresAuditLog(
        session=session,
        api_key_id=api_key_id,
        owner_user_id=owner_user_id,
    )


def configured_llm_target(settings: Settings) -> tuple[str, str]:
    """Return the configured provider/model used when no call was made."""
    if settings.llm_provider == "groq":
        return "groq", settings.groq_model
    return "fake", "fake"


def build_api_key_store(settings: Settings, session: Session) -> ApiKeyStore:
    """Build the API key store with an injected DB session."""
    return PostgresApiKeyStore(session=session)


def build_user_store(settings: Settings, session: Session) -> UserStore:
    """Build the user store with an injected DB session."""
    return PostgresUserStore(session=session)


def build_session_store(settings: Settings, session: Session) -> SessionStore:
    """Build the session store with an injected DB session."""
    return PostgresSessionStore(session=session)


def build_password_hasher(settings: Settings) -> PasswordHasher:
    """Build the Argon2id password hasher."""
    return Argon2PasswordHasher()


def build_auth_rate_limiter(settings: Settings) -> RateLimiter:
    """Build the in-memory auth rate limiter."""
    return InMemoryRateLimiter()


def build_erasure_stores(
    settings: Settings,
    session: Session,
    api_key_id: uuid.UUID,
    owner_user_id: uuid.UUID,
) -> list[ErasureStore]:
    """Build all erasure stores for one owner/key scope."""
    return [
        PostgresErasureStore(
            session=session,
            owner_user_id=owner_user_id,
            api_key_id=api_key_id,
        )
    ]
