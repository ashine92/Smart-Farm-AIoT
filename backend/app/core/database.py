"""
Database configuration with async SQLAlchemy engine and session management.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.async_database_url,
    echo=settings.debug,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=300,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    pass


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for dependency injection."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_session_context() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for async database session (non-DI usage)."""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """Create all database tables and apply non-destructive schema upgrades."""
    from sqlalchemy import text

    async with engine.begin() as conn:
        tables = [
            table for table in Base.metadata.sorted_tables
            if table.name not in {"telemetry_raw", "telemetry_agg"}
        ]
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))

        # Ensure new Temporal RAG & Tiered Trust columns exist on existing installations
        alter_statements = [
            "ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS trust_tier VARCHAR(30) NOT NULL DEFAULT 'SILVER_UNVERIFIED'",
            "ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS supersedes_document_id UUID REFERENCES knowledge_documents(id) ON DELETE SET NULL",
            "ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS is_superseded BOOLEAN NOT NULL DEFAULT FALSE",
        ]
        for stmt in alter_statements:
            try:
                await conn.execute(text(stmt))
            except Exception:
                pass


async def close_db() -> None:
    """Dispose of the database engine."""
    await engine.dispose()
