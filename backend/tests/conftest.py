"""Test configuration and fixtures."""

import asyncio
import os
from collections.abc import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from fakeredis import FakeServer
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.app.core.config import Settings
from tests.utils.auth import create_test_tenant, create_test_user
from tests.utils.database import TestDatabase


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop]:
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Create test settings with temporary database."""
    # Create a temporary database name
    temp_db_name = f"test_ai_marketing_suite_{os.getpid()}"

    # Override settings for testing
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
        db.run_migrations()  # this calls alembic.command.upgrade(...) -> env.py
    finally:
        try:
            loop.close()
        finally:
            asyncio.set_event_loop(None)

@pytest_asyncio.fixture(scope="session")
async def test_database(test_settings: Settings) -> AsyncGenerator[TestDatabase]:
    """Create and manage test database."""
    db = TestDatabase(test_settings)

    # Check if PostgreSQL is available
    try:
        await db.create_database()
        await asyncio.to_thread(_run_migrations_with_loop, db)
        yield db
        await db.cleanup()
    except Exception as e:
        pytest.skip(f"PostgreSQL not available: {e}")


@pytest_asyncio.fixture(scope="session")
async def test_engine(test_database: TestDatabase):
    """Create async test engine."""
    engine = create_async_engine(
        str(test_database.settings.SQLALCHEMY_DATABASE_URI),
        echo=False,
        pool_pre_ping=True,
        pool_recycle=300,
    )
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession]:
    """Create test database session."""
    # Use a single connection with an outer transaction
    async with test_engine.connect() as conn:
        outer = await conn.begin()
        try:
            # Bind the session to this connection
            Session = async_sessionmaker(bind=conn, class_=AsyncSession, expire_on_commit=False)
            async with Session() as session:
                # Begin a nested (savepoint) transaction
                await session.begin_nested()

                # When the nested transaction ends (via commit in app code),
                # automatically start a new one so the session stays usable.
                @event.listens_for(session.sync_session, "after_transaction_end")
                def _restart_savepoint(sess, trans):
                    if trans.nested and not trans._parent.nested:
                        sess.begin_nested()

                yield session

            # Roll back everything done in the test
            await outer.rollback()
        finally:
            # Ensure connection goes back to pool cleanly
            if outer.is_active:
                await outer.rollback()


@pytest_asyncio.fixture
async def fake_redis_server() -> AsyncGenerator[FakeServer]:
    """Create fake Redis server for testing."""
    server = FakeServer()
    yield server


@pytest.fixture
def client(test_database: TestDatabase) -> Generator[TestClient]:
    """Create test client with overridden dependencies."""
    import importlib

    import src.app.main as app_module
    from src.app.core.config import settings as app_settings
    from src.app.core.deps import get_db

    # Override settings
    for key, value in test_database.settings.model_dump().items():
        setattr(app_settings, key, value)

    # Create test client
    # IMPORTANT: reload the app module so it picks up the overridden settings
    app_module = importlib.reload(app_module)
    app = app_module.app

    # Create test client AFTER reloading the app
    with TestClient(app) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession):
    """Create a test user."""
    return await create_test_user(db_session)


@pytest_asyncio.fixture
async def test_tenant(db_session: AsyncSession):
    """Create a test tenant."""
    return await create_test_tenant(db_session)


@pytest_asyncio.fixture
async def authenticated_client(client: TestClient, test_user, test_tenant):
    """Create authenticated test client."""
    from tests.utils.auth import create_access_token

    # Create access token
    token = create_access_token(test_user.id)

    # Set authorization header
    client.headers.update({"Authorization": f"Bearer {token}"})

    return client


# Auto-use fixtures
@pytest.fixture(autouse=True)
def setup_test_environment(test_settings: Settings):
    """Setup test environment variables."""
    # Override the global settings
    import src.app.core.config

    original_settings = src.app.core.config.settings
    src.app.core.config.settings = test_settings

    yield

    # Restore original settings
    src.app.core.config.settings = original_settings


@pytest.fixture(autouse=True)
def mock_external_apis(monkeypatch):
    """Mock external API calls."""

    # Mock OpenAI
    async def mock_openai_create(*args, **kwargs):
        return type(
            "MockResponse",
            (),
            {
                "choices": [
                    type(
                        "Choice",
                        (),
                        {
                            "message": type(
                                "Message", (), {"content": '{"test": "response"}'}
                            )()
                        },
                    )()
                ]
            },
        )()

    # Mock SerpAPI
    def mock_serpapi_search(*args, **kwargs):
        return {"organic_results": []}

    # Mock Firecrawl
    async def mock_firecrawl_scrape(*args, **kwargs):
        return {"content": "test content"}

    # Mock Semrush
    async def mock_semrush_request(*args, **kwargs):
        return {"data": []}

    # Apply mocks - handle missing modules gracefully
    try:
        monkeypatch.setattr(
            "openai.AsyncOpenAI.chat.completions.create", mock_openai_create
        )
    except (ImportError, AttributeError):
        pass

    try:
        monkeypatch.setattr("serpapi.GoogleSearch.get_dict", mock_serpapi_search)
    except (ImportError, AttributeError):
        pass

    yield
