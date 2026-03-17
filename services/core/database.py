"""Async SQLAlchemy 2.0 database setup and shared base model."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, MetaData, Uuid, func, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from services.core.config import BaseServiceSettings

# Naming convention for constraints so Alembic auto-generates sensible names.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""

    metadata = metadata


class TenantMixin:
    """Mixin that adds multi-tenancy (org_id) and timestamp columns.

    Every tenant-scoped table should inherit from this mixin so that
    Row-Level Security policies can filter on ``org_id``.
    """

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


def create_engine(settings: BaseServiceSettings, **kwargs: Any) -> AsyncEngine:
    """Create an async SQLAlchemy engine with sensible pool defaults."""
    pool_defaults: dict[str, Any] = {
        "pool_size": 10,
        "max_overflow": 20,
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "echo": settings.debug,
    }
    pool_defaults.update(kwargs)
    return create_async_engine(settings.database_url, **pool_defaults)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return a session factory bound to *engine*."""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


# Module-level references set during application startup via ``init_db``.
_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_db(settings: BaseServiceSettings) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Initialise the module-level engine and session factory.

    Returns the ``(engine, session_factory)`` tuple so callers can also
    keep local references.
    """
    global _engine, _session_factory  # noqa: PLW0603
    _engine = create_engine(settings)
    _session_factory = create_session_factory(_engine)
    return _engine, _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an ``AsyncSession``.

    The session is committed on success and rolled back on exception,
    then closed in the ``finally`` block.
    """
    if _session_factory is None:
        raise RuntimeError(
            "Database not initialised. Call init_db(settings) during app startup."
        )
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def set_tenant_context(session: AsyncSession, org_id: str) -> None:
    """Set the PostgreSQL session variable used by RLS policies.

    Every query executed within the same session afterwards will have
    ``current_setting('app.current_org')`` equal to *org_id*.
    """
    await session.execute(text("SET app.current_org = :org_id"), {"org_id": org_id})
