"""Test database functionality and models."""

from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.user import User
from tests.utils.factories import TenantFactory, UserFactory


class TestDatabaseModels:
    """Test database models and relationships."""

    @pytest.mark.asyncio
    async def test_user_creation(self, db_session: AsyncSession):
        """Test user model creation."""
        user = await UserFactory.create(
            db_session, email="test@example.com", username="test_user", name="Test User"
        )

        assert user.id is not None
        assert user.email == "test@example.com"
        assert user.username == "test_user"
        assert user.name == "Test User"
        assert user.is_active is True
        assert user.is_deleted is False
        assert user.created_at is not None
        assert user.updated_at is not None

    @pytest.mark.asyncio
    async def test_tenant_creation(self, db_session: AsyncSession):
        """Test tenant model creation."""
        tenant = await TenantFactory.create(
            db_session, name="Test Company", domain="test.com"
        )

        assert tenant.id is not None
        assert tenant.name == "Test Company"
        assert tenant.domain == "test.com"
        assert tenant.is_deleted is False

    @pytest.mark.asyncio
    async def test_user_tenant_relationship(self, db_session: AsyncSession):
        """Test user-tenant relationship."""
        from tests.utils.factories import TenantUserFactory

        user = await UserFactory.create(db_session, email="user@test.com", username="user_test")
        tenant = await TenantFactory.create(db_session, domain="test.com")

        tenant_user = await TenantUserFactory.create(
            db_session, user=user, tenant=tenant, role="admin"
        )

        assert tenant_user.user_id == user.id
        assert tenant_user.tenant_id == tenant.id
        assert tenant_user.role == "admin"

    @pytest.mark.asyncio
    async def test_soft_delete(self, db_session: AsyncSession):
        """Test soft delete functionality."""
        user = await UserFactory.create(db_session, email="delete@test.com", username="delete_user")
        user_id = user.id

        # Mark as deleted
        user.is_deleted = True
        await db_session.commit()

        # Query should not return deleted user
        stmt = select(User).where(User.id == user_id, User.is_deleted.is_(False))
        result = await db_session.execute(stmt)
        deleted_user = result.scalar_one_or_none()

        assert deleted_user is None

        # But direct query should still find it
        stmt = select(User).where(User.id == user_id)
        result = await db_session.execute(stmt)
        existing_user = result.scalar_one_or_none()

        assert existing_user is not None
        assert existing_user.is_deleted is True

    @pytest.mark.asyncio
    async def test_unique_constraints(self, db_session: AsyncSession):
        """Test unique constraints."""
        # Create first user
        await UserFactory.create(db_session, email="unique@test.com", username="unique_user")

        # Try to create another user with same email
        with pytest.raises(Exception):  # Should raise IntegrityError
            await UserFactory.create(db_session, email="unique@test.com", username="unique_user_2")
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_model_timestamps(self, db_session: AsyncSession):
        """Test model timestamp updates."""
        import asyncio

        user = await UserFactory.create(db_session, email="timestamp@test.com", username="timestamp_user")
        original_updated_at = user.updated_at

        # Wait a bit to ensure timestamp difference
        await asyncio.sleep(0.1)

        # Update user
        user.name = "Updated Name"
        await db_session.commit()
        await db_session.refresh(user)

        assert user.updated_at > original_updated_at

    @pytest.mark.asyncio
    async def test_database_transaction_rollback(self, db_session: AsyncSession):
        """Test transaction rollback."""
        # This test ensures our test setup properly rolls back transactions
        user_count_before = len(
            (await db_session.execute(select(User))).scalars().all()
        )

        try:
            # Create a user
            user = User(
                email="rollback@test.com",
                username="rollback_user",
                name="Rollback Test",
                hashed_password="test_hash",
                created_at=datetime.now(),
                updated_at=datetime.now(),
            )
            db_session.add(user)
            await db_session.flush()  # Flush but don't commit

            # Simulate an error
            raise Exception("Simulated error")

        except Exception:
            # The transaction should be rolled back automatically by our fixture
            pass

        # Verify user was not persisted due to rollback
        user_count_after = len((await db_session.execute(select(User))).scalars().all())
        assert user_count_after == user_count_before
