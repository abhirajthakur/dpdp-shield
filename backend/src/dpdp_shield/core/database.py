"""Database engine, session factory and session dependencies.

One engine is shared by the app. Each request gets its own session from
``get_db`` and closes it when the request finishes.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from dpdp_shield.core.config import get_settings


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""


settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    """Yield a database session for one request and close it afterwards."""
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
