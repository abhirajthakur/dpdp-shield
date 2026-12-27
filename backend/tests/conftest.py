"""Shared Postgres fixtures for backend tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from dpdp_shield.adapters.stores.audit import PostgresAuditLog
from dpdp_shield.adapters.stores.vault import PostgresVault
from dpdp_shield.core.config import get_settings
from dpdp_shield.registry import build_audit_log, build_vault

VAULT_KEY = "BD-tc3WGbYjfCEoBUbU9IbYY9ghKG-VcyjOVk5119x8="


@pytest.fixture(scope="session")
def migrated_database_url() -> str:
    """Run Alembic migrations against the dedicated test database once."""
    url = get_settings().test_database_url
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return url


@pytest.fixture(scope="session")
def test_engine(migrated_database_url: str) -> Iterator[Engine]:
    """Create one engine for the test database."""
    engine = create_engine(migrated_database_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture
def database_url(db_session: Session, migrated_database_url: str) -> str:
    """Return the test database URL with tables cleaned around each test."""
    return migrated_database_url


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """Yield a clean session and truncate tables around each test."""
    with test_engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE audit_entries, vault_entries RESTART IDENTITY"))
    session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        with test_engine.begin() as conn:
            conn.execute(
                text("TRUNCATE TABLE audit_entries, vault_entries RESTART IDENTITY")
            )


@pytest.fixture
def vault(db_session: Session) -> PostgresVault:
    """Return a Postgres vault using the test session."""
    settings = get_settings().model_copy(update={"vault_encryption_key": VAULT_KEY})
    return cast(PostgresVault, build_vault(settings, db_session))


@pytest.fixture
def audit_log(db_session: Session) -> PostgresAuditLog:
    """Return a Postgres audit log using the test session."""
    return cast(PostgresAuditLog, build_audit_log(get_settings(), db_session))
