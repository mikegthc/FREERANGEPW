"""Authentication utilities for testing."""

from datetime import UTC, datetime, timedelta

from jose import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User


async def create_test_user(
    db: AsyncSession,
    email: str = "test@example.com",
    username: str = "test_user",
    name: str = "Test User",
    is_superuser: bool = False,
    **kwargs,
) -> User:
    """Create a test user."""
    user = User(
        email=email,
        username=username,
        name=name,
        hashed_password="$2b$12$test_hash",  # Dummy hash for testing
        is_superuser=is_superuser,
        is_active=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        **kwargs,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def create_test_tenant(
    db: AsyncSession, name: str = "Test Tenant", domain: str = "test.com", **kwargs
) -> Tenant:
    """Create a test tenant."""
    tenant = Tenant(name=name, domain=domain, **kwargs)
    db.add(tenant)
    await db.commit()
    await db.refresh(tenant)
    return tenant


async def create_test_tenant_user(
    db: AsyncSession, user: User, tenant: Tenant, role: str = "user"
) -> TenantUser:
    """Create a test tenant user relationship."""
    tenant_user = TenantUser(user_id=user.id, tenant_id=tenant.id, role=role)
    db.add(tenant_user)
    await db.commit()
    await db.refresh(tenant_user)
    return tenant_user


def create_access_token(user_id: int, expires_delta: timedelta | None = None) -> str:
    """Create access token for testing."""
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    to_encode = {"exp": expire, "sub": str(user_id), "type": "access"}
    encoded_jwt = jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )
    return encoded_jwt


def create_refresh_token(user_id: int) -> str:
    """Create refresh token for testing."""
    expire = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode = {"exp": expire, "sub": str(user_id), "type": "refresh"}
    encoded_jwt = jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )
    return encoded_jwt


class AuthenticatedClient:
    """Test client with authentication helpers."""

    def __init__(self, client, user: User):
        self.client = client
        self.user = user
        self.token = create_access_token(user.id)
        self.client.headers.update({"Authorization": f"Bearer {self.token}"})

    def get(self, *args, **kwargs):
        return self.client.get(*args, **kwargs)

    def post(self, *args, **kwargs):
        return self.client.post(*args, **kwargs)

    def put(self, *args, **kwargs):
        return self.client.put(*args, **kwargs)

    def delete(self, *args, **kwargs):
        return self.client.delete(*args, **kwargs)

    def patch(self, *args, **kwargs):
        return self.client.patch(*args, **kwargs)


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    """Get user by email."""
    stmt = select(User).where(User.email == email, User.is_deleted.is_(False))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def get_tenant_by_domain(db: AsyncSession, domain: str) -> Tenant | None:
    """Get tenant by domain."""
    stmt = select(Tenant).where(Tenant.domain == domain, Tenant.is_deleted.is_(False))
    result = await db.execute(stmt)
    return result.scalar_one_or_none()
