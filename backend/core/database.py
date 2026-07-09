"""
Async database engine and session factory.

Design decisions:
- async engine (asyncpg driver) for non-blocking I/O under concurrent load.
- AsyncSession with expire_on_commit=False avoids lazy-load errors after commit;
  callers work with already-loaded attributes without a second round-trip.
- get_db is an async generator dependency; SQLAlchemy session is always closed
  (via finally) even when the request handler raises an exception.
- Pool settings (pool_size, max_overflow) are configurable so they can be tuned
  per environment without code changes.
- NullPool is used in Alembic migrations (synchronous context) to avoid
  asyncpg conflicts.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from core.config import get_settings
from core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class Base(DeclarativeBase):
    """Shared declarative base for all SQLAlchemy models."""
    pass


def _build_engine():
    return create_async_engine(
        settings.database.url,
        echo=settings.is_development,
        pool_size=settings.database.pool_size,
        max_overflow=settings.database.max_overflow,
        pool_pre_ping=settings.database.pool_pre_ping,
        pool_recycle=settings.database.pool_recycle,
    )


engine = _build_engine()

AsyncSessionFactory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an AsyncSession per request.

    Usage:
        @router.get("/example")
        async def handler(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_connection() -> bool:
    """Probe database connectivity; used by the readiness health-check endpoint."""
    try:
        from sqlalchemy import text
        async with AsyncSessionFactory() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("database_connection_failed", error=str(exc))
        return False
