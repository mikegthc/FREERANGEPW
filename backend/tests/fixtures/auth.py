"""Authentication fixtures for testing.

This module provides fixtures for user authentication, tenant management, and authenticated test clients.
"""

from collections.abc import Generator

import pytest
import pytest_asyncio
from fakeredis.aioredis import FakeRedis
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from tests.factories import TenantFactory, TenantUserFactory, UserFactory
from tests.utils.auth import create_access_token
from tests.utils.database import TestDatabase


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Create a test user.

    Returns a User instance that persists for the duration of the test. The user is automatically cleaned up via
    transaction rollback.
    """
    user: User = UserFactory.build()
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def test_superuser(db_session: AsyncSession) -> User:
    """Create a test superuser.

    Returns a superuser with elevated privileges for testing admin endpoints.
    """
    user: User = UserFactory.build(
        email="superuser@example.com",
        username="superuser",
        name="Super User",
        is_superuser=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def test_tenant(db_session: AsyncSession) -> Tenant:
    """Create a test tenant.

    Returns a Tenant instance for multi-tenant testing.
    """
    tenant: Tenant = TenantFactory.build()
    db_session.add(tenant)
    await db_session.commit()
    await db_session.refresh(tenant)
    return tenant


@pytest_asyncio.fixture
async def test_tenant_user(db_session: AsyncSession, test_user: User, test_tenant: Tenant) -> TenantUser:
    """Create a test tenant-user relationship.

    Associates the test_user with test_tenant, allowing tenant-scoped operations.
    """
    tenant_user: TenantUser = TenantUserFactory.build(
        user=test_user,
        tenant=test_tenant,
        role="admin",
    )
    db_session.add(tenant_user)
    await db_session.commit()
    await db_session.refresh(tenant_user)
    return tenant_user


@pytest_asyncio.fixture
async def test_tenant_superuser(db_session: AsyncSession, test_superuser: User, test_tenant: Tenant) -> TenantUser:
    """Create a test tenant-user relationship.

    Associates the test_user with test_tenant, allowing tenant-scoped operations.
    """
    tenant_user: TenantUser = TenantUserFactory.build(
        user=test_superuser,
        tenant=test_tenant,
    )
    db_session.add(tenant_user)
    await db_session.commit()
    await db_session.refresh(tenant_user)
    return tenant_user


@pytest.fixture
def client(test_database: TestDatabase, arq_redis: FakeRedis, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient]:
    """Create test client with overridden dependencies.

    This fixture:
    - Overrides global settings with test settings
    - Uses fake Redis from redis_client fixture
    - Mocks FastAPILimiter to avoid rate limiting
    - Reloads the app module to pick up overrides
    """
    import importlib

    import src.app.main as app_module
    from src.app.core.config import settings as app_settings

    # Override settings
    for key, value in test_database.settings.model_dump().items():
        setattr(app_settings, key, value)

    async def mock_get_arq_redis(*args, **kwargs):
        return arq_redis

    async def mock_fastapi_limiter_init(*args, **kwargs):
        pass

    async def mock_close_redis_connections(*args, **kwargs):
        await arq_redis.close()

    # Apply mocks before reloading (except FastAPILimiter which must be after reload)
    monkeypatch.setattr("src.app.core.redis_pool.get_arq_redis", mock_get_arq_redis)
    monkeypatch.setattr("src.app.core.redis_pool.close_redis_connections", mock_close_redis_connections)

    # Reload the database module to pick up new settings for engine creation
    import src.app.core.db.database as db_module

    importlib.reload(db_module)

    # Reload the app module so it picks up the overridden settings
    app_module = importlib.reload(app_module)
    app = app_module.app

    # Patch FastAPILimiter.init to be a no-op during lifespan startup
    from fastapi_limiter import FastAPILimiter

    async def mock_init(cls, *args, **kwargs):
        # Set required attributes so RateLimiter dependency doesn't fail on redis check
        cls.redis = arq_redis
        cls.prefix = "fastapi-limiter"

        async def mock_identifier(request):
            return "test"

        cls.identifier = mock_identifier

        async def mock_http_callback(request, response, pexpire):
            pass

        cls.http_callback = mock_http_callback
        cls.lua_sha = None  # Will be checked below

    monkeypatch.setattr(FastAPILimiter, "init", classmethod(mock_init))

    # Also override the RateLimiter __call__ to be a no-op (avoid lua script issues with fakeredis)
    from fastapi_limiter.depends import RateLimiter

    async def mock_rate_limiter_call(self, request, response):
        # Skip rate limiting entirely in tests
        pass

    monkeypatch.setattr(RateLimiter, "__call__", mock_rate_limiter_call)

    with TestClient(app) as test_client:
        yield test_client


@pytest_asyncio.fixture
async def authenticated_client(
    client: TestClient, test_tenant_user: TenantUser, db_session: AsyncSession
) -> TestClient:
    """Create authenticated test client.

    Returns a TestClient with a valid Bearer token in the Authorization header. Also creates a tenant-user relationship
    for the test user.
    """

    # Create access token
    token = create_access_token(test_tenant_user.user_id)

    # Set authorization header
    client.headers.update({"Authorization": f"Bearer {token}"})

    return client


@pytest_asyncio.fixture
async def superuser_client(
    client: TestClient, test_tenant_superuser: TenantUser, db_session: AsyncSession
) -> TestClient:
    """Create authenticated test client with superuser privileges.

    Returns a TestClient with a valid Bearer token for a superuser.
    """
    # Create access token
    token = create_access_token(test_tenant_superuser.user_id)

    # Set authorization header
    client.headers.update({"Authorization": f"Bearer {token}"})

    return client
