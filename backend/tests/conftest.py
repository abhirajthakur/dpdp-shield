"""Shared Postgres fixtures for backend tests."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from dpdp_shield.adapters.stores.api_keys import PostgresApiKeyStore
from dpdp_shield.adapters.stores.audit import PostgresAuditLog
from dpdp_shield.adapters.stores.models.users import User as UserRow
from dpdp_shield.adapters.stores.sessions import PostgresSessionStore
from dpdp_shield.adapters.stores.users import PostgresUserStore
from dpdp_shield.core.config import get_settings
from dpdp_shield.registry import (
    build_api_key_store,
    build_audit_log,
    build_session_store,
    build_user_store,
)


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
        conn.execute(
            text(
                "TRUNCATE TABLE sessions, api_keys, audit_log, users "
                "RESTART IDENTITY CASCADE"
            )
        )
    session_factory = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        with test_engine.begin() as conn:
            conn.execute(
                text(
                    "TRUNCATE TABLE sessions, api_keys, audit_log, users "
                    "RESTART IDENTITY CASCADE"
                )
            )


@pytest.fixture
def user_id(db_session: Session) -> str:
    """Create a test user and return its UUID as a string."""
    uid = uuid.uuid4()
    db_session.add(
        UserRow(
            id=uid,
            email=f"{uid}@example.com",
            password_hash="fake-hash",
        )
    )
    db_session.commit()
    return str(uid)


@pytest.fixture
def user_store(db_session: Session) -> PostgresUserStore:
    """Return a Postgres user store using the test session."""
    return cast(PostgresUserStore, build_user_store(get_settings(), db_session))


@pytest.fixture
def api_key_id(db_session: Session, user_id: str) -> str:
    """Create a test API key and return its UUID as a string."""
    settings = get_settings()
    key_store = build_api_key_store(settings, db_session)
    key_id, _raw_key = key_store.create_key(uuid.UUID(user_id), "test-key")
    return str(key_id)


@pytest.fixture
def raw_api_key(db_session: Session, user_id: str) -> str:
    """Create a test API key and return the raw key."""
    settings = get_settings()
    key_store = build_api_key_store(settings, db_session)
    _key_id, raw_key = key_store.create_key(uuid.UUID(user_id), "test-key")
    return raw_key


@pytest.fixture
def session_store(db_session: Session) -> PostgresSessionStore:
    """Return a Postgres session store using the test session."""
    return cast(
        PostgresSessionStore,
        build_session_store(get_settings(), db_session),
    )


@pytest.fixture
def audit_log(db_session: Session, api_key_id: str, user_id: str) -> PostgresAuditLog:
    """Return a Postgres audit log for the test API key using the test session."""
    settings = get_settings()
    return cast(
        PostgresAuditLog,
        build_audit_log(
            settings,
            db_session,
            uuid.UUID(api_key_id),
            uuid.UUID(user_id),
        ),
    )


@pytest.fixture
def api_key_store(db_session: Session) -> PostgresApiKeyStore:
    """Return a Postgres API key store using the test session."""
    return cast(
        PostgresApiKeyStore, build_api_key_store(get_settings(), db_session)
    )
