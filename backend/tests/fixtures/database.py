"""Database fixtures for testing.

This module provides fixtures for database session management with transaction rollback per test.
"""

import asyncio
import os
from collections.abc import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.app.core.config import Settings
from tests.utils.database import TestDatabase


@pytest.fixture(scope="session")
def event_loop_policy() -> asyncio.AbstractEventLoopPolicy:
    """Set event loop policy for the session."""
    return asyncio.get_event_loop_policy()


@pytest.fixture(scope="session")
def event_loop(event_loop_policy: asyncio.AbstractEventLoopPolicy) -> Generator[asyncio.AbstractEventLoop]:
    """Create an event loop for the session."""
    loop = event_loop_policy.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Create test settings with temporary database.

    Provides configuration for:
    - Temporary PostgreSQL database (named test_ai_marketing_suite_<pid>)
    - Mock API keys for external services
    - Disabled rate limiting
    - Short worker timeouts for faster tests
    """
    temp_db_name = f"test_ai_marketing_suite_{os.getpid()}"

    test_settings = Settings(
        POSTGRES_DB=temp_db_name,
        POSTGRES_SERVER=os.getenv("POSTGRES_SERVER", "localhost"),
        POSTGRES_USER=os.getenv("POSTGRES_USER", "postgres"),
        POSTGRES_PASSWORD=os.getenv("POSTGRES_PASSWORD", "password"),
        POSTGRES_PORT=int(os.getenv("POSTGRES_PORT", "5432")),
        DB_ECHO_LOG=False,
        # Use fake Redis for testing
        REDIS_QUEUE_HOST="localhost",
        REDIS_QUEUE_PORT=6379,
        REDIS_CACHE_HOST="localhost",
        REDIS_CACHE_PORT=6379,
        # Mock external APIs
        MOCK_API=True,
        OPENAI_API_KEY="test-key",
        SERPAPI_KEY="test-key",
        FIRECRAWL_API_KEY="test-key",
        SEMRUSH_API_KEY="test-key",
        # Test JWT settings
        SECRET_KEY="test-secret-key-for-testing-only",
        ACCESS_TOKEN_EXPIRE_MINUTES=30,
        # Disable rate limiting for tests
        WORKER_JOB_TIMEOUT=30,
        WORKER_MAX_JOBS=5,
    )

    return test_settings


def _run_migrations_with_loop(db: TestDatabase) -> None:
    """Run Alembic in a worker thread that has its own event loop."""
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        db.run_migrations()
    finally:
        try:
            loop.close()
        finally:
            asyncio.set_event_loop(None)


@pytest_asyncio.fixture(scope="session")
async def test_database(test_settings: Settings) -> AsyncGenerator[TestDatabase]:
    """Create and manage test database.

    This fixture:
    - Creates a temporary PostgreSQL database
    - Runs Alembic migrations
    - Cleans up after the test session
    """
    db = TestDatabase(test_settings)

    try:
        await db.create_database()
        await asyncio.to_thread(_run_migrations_with_loop, db)
        yield db
        await db.cleanup()
    except Exception as e:
        pytest.skip(f"PostgreSQL not available: {e}")


@pytest_asyncio.fixture
async def test_engine(test_database: TestDatabase) -> AsyncGenerator[AsyncEngine]:
    """Create async test engine.

    Function-scoped to ensure each test gets an engine in its own event loop, avoiding 'Task attached to a different
    loop' errors.

    Uses NullPool to avoid connection pooling issues across tests.
    """
    engine = create_async_engine(
        str(test_database.settings.SQLALCHEMY_DATABASE_URI),
        echo=False,
        poolclass=NullPool,
        pool_pre_ping=True,
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession]:
    """Create test database session with transaction rollback.

    This fixture provides test isolation by:
    - Wrapping each test in an outer transaction
    - Using nested savepoints for commits within tests
    - Rolling back all changes after the test completes

    This ensures tests don't pollute each other's data.
    """
    async with test_engine.connect() as conn:
        outer = await conn.begin()
        try:
            Session = async_sessionmaker(bind=conn, class_=AsyncSession, expire_on_commit=False)
            async with Session() as session:
                await session.begin_nested()

                @event.listens_for(session.sync_session, "after_transaction_end")
                def _restart_savepoint(sess, trans):
                    if trans.nested and not trans._parent.nested:
                        try:
                            sess.begin_nested()
                        except InvalidRequestError:
                            # Transaction context manager is closing, skip restart
                            pass

                yield session

            await outer.rollback()
        finally:
            if outer.is_active:
                await outer.rollback()


@pytest.fixture(autouse=True, scope="session")
def setup_test_environment(test_settings: Settings) -> Generator[None]:
    """Setup test environment variables.

    Auto-use fixture that overrides global settings with test settings for the duration of each test.
    """
    import src.app.core.config

    original_settings = src.app.core.config.settings
    src.app.core.config.settings = test_settings

    yield

    src.app.core.config.settings = original_settings
