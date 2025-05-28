"""Database session management for ARQ workers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from src.app.core.db.database import async_session


@asynccontextmanager
async def get_db_session() -> AsyncIterator:
    """Get a fresh database session for each job."""
    async with async_session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
