"""Database configuration."""
from typing import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.app.core.config import settings
from .base_model import Base

# Create async engine
engine = create_async_engine(
    str(settings.SQLALCHEMY_DATABASE_URI),
    echo=settings.DB_ECHO_LOG,
)

# Create sync engine for migrations and testing
sync_engine = create_engine(
    str(settings.SQLALCHEMY_DATABASE_URI).replace("postgresql+asyncpg", "postgresql"),
    echo=settings.DB_ECHO_LOG,
)

# Create session factories
async_session = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

local_session = sessionmaker(
    sync_engine,
    expire_on_commit=False,
)

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
