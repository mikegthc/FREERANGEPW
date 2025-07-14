"""Database configuration."""

from collections.abc import AsyncGenerator

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from src.app.core.config import settings

# Create async engine
engine = create_async_engine(
    str(settings.SQLALCHEMY_DATABASE_URI),
    echo=settings.DB_ECHO_LOG,
    # ── connection-health tweaks
    pool_pre_ping=True,
    pool_recycle=1_800,
    # ── sizing / timeout knobs
    pool_size=20,
    max_overflow=40,
    pool_timeout=30,
)

# Create sync engine for migrations and testing
sync_engine = create_engine(
    str(settings.SQLALCHEMY_DATABASE_URI).replace("postgresql+asyncpg", "postgresql"),
    echo=settings.DB_ECHO_LOG,
)

# Create session factories
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False, future=True)

local_session = sessionmaker(
    sync_engine,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Get database session."""
    async with async_session() as session:
        yield session
