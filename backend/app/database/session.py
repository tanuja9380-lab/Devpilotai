"""Async SQLAlchemy session management for DevPilot AI."""
from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine: AsyncEngine | None = None
_async_session_factory: async_sessionmaker[AsyncSession] | None = None


def _get_connect_args(url: str) -> dict:
    if url.startswith("sqlite"):
        return {"check_same_thread": False}
    return {}


def get_engine() -> AsyncEngine:
    global _engine, _async_session_factory
    if _engine is None:
        settings = get_settings()
        url = settings.database_url
        connect_args = _get_connect_args(url)

        is_sqlite = url.startswith("sqlite")
        engine_kwargs: dict = {"connect_args": connect_args}
        if not is_sqlite:
            engine_kwargs.update({"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20})

        _engine = create_async_engine(url, **engine_kwargs)

        if is_sqlite:
            from sqlalchemy import event

            @event.listens_for(_engine.sync_engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, _connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

        _async_session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            autocommit=False,
        )
        logger.info("Database engine created", extra={"extra_data": {"url_scheme": url.split(":")[0]}})
    return _engine


async def init_db() -> None:
    """Create all tables (dev/test). In production, Alembic manages schema."""
    from app.database.base import Base  # noqa: F401 — imports all models
    import app.models  # noqa: F401

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables verified/created")


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the async session factory (for Celery tasks and scripts)."""
    if _async_session_factory is None:
        get_engine()
    assert _async_session_factory is not None
    return _async_session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields an async database session."""
    if _async_session_factory is None:
        get_engine()
    assert _async_session_factory is not None
    async with _async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def reset_engine() -> None:
    """For testing: dispose engine and clear singletons."""
    global _engine, _async_session_factory
    if _engine is not None:
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_engine.dispose())
            else:
                loop.run_until_complete(_engine.dispose())
        except Exception:
            pass
    _engine = None
    _async_session_factory = None
