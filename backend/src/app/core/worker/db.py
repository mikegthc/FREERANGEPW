"""Database session management for ARQ workers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import async_session

# consider refactoring, duplicated
@asynccontextmanager
async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Get a fresh database session for each job."""
    async with async_session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
