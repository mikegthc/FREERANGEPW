"""Tests for TenantUserCRUD operations.

This module tests the TenantUser repository layer including create, read, update, and list operations with filtering by
user and tenant.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.crud_tenant_users import crud_tenant_users
from src.app.schemas.tenant_user import TenantUserCreate
from tests.factories.user import TenantFactory, TenantUserFactory, UserFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestTenantUserCRUD:
    """Test TenantUserCRUD operations."""

    # ==================== get_tenant_user tests ====================

    async def test_get_tenant_user_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test retrieving a tenant_user by user_id and tenant_id."""
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="admin",
        )
        db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_tenant_users.get_tenant_user(
            db_session, user_id=test_user.id, tenant_id=test_tenant.id
        )

        assert result is not None
        assert result.user_id == test_user.id
        assert result.tenant_id == test_tenant.id
        assert result.role == "admin"

    async def test_get_tenant_user_not_found(
        self,
        db_session: AsyncSession,
    ):
        """Test that getting a non-existent tenant_user returns None."""
        result = await crud_tenant_users.get_tenant_user(
            db_session, user_id=0, tenant_id=0
        )

        assert result is None

    async def test_get_tenant_user_returns_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that get_tenant_user returns deleted records (no is_deleted filter)."""
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="member",
            is_deleted=True,
        )
        db_session.add(tenant_user)
        await db_session.commit()
        await db_session.refresh(tenant_user)

        result = await crud_tenant_users.get_tenant_user(
            db_session, user_id=test_user.id, tenant_id=test_tenant.id
        )

        assert result is not None
        assert result.is_deleted is True
        assert tenant_user.id == result.id
        assert result.user_id == test_user.id
        assert result.tenant_id == test_tenant.id

    # ==================== get_users_by_tenant tests ====================

    async def test_get_users_by_tenant_success(
        self,
        db_session: AsyncSession,
        test_tenant,
    ):
        """Test retrieving all users for a tenant."""
        users = [UserFactory.build() for _ in range(3)]
        db_session.add_all(users)
        await db_session.commit()

        for user in users:
            tenant_user = TenantUserFactory.build(
                user=user,
                tenant=test_tenant,
                role="member",
            )
            db_session.add(tenant_user)
        await db_session.commit()
        user_ids = {user.id for user in users}

        result = await crud_tenant_users.get_users_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert len(result) == 3
        assert all(tu.tenant_id == test_tenant.id for tu in result)
        assert {tu.user_id for tu in result} == user_ids

    async def test_get_users_by_tenant_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
    ):
        """Test that get_users_by_tenant excludes soft-deleted records."""
        user1 = UserFactory.build()
        user2 = UserFactory.build()
        db_session.add_all([user1, user2])
        await db_session.commit()

        tenant_user1 = TenantUserFactory.build(
            user=user1,
            tenant=test_tenant,
            role="member",
            is_deleted=False,
        )
        tenant_user2 = TenantUserFactory.build(
            user=user2,
            tenant=test_tenant,
            role="member",
            is_deleted=True,
        )
        db_session.add_all([tenant_user1, tenant_user2])
        await db_session.commit()

        result = await crud_tenant_users.get_users_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert len(result) == 1
        assert result[0].user_id == user1.id

    async def test_get_users_by_tenant_pagination(
        self,
        db_session: AsyncSession,
        test_tenant,
    ):
        """Test pagination with skip and limit parameters."""
        users = [UserFactory.build() for _ in range(5)]
        db_session.add_all(users)
        await db_session.commit()

        for user in users:
            tenant_user = TenantUserFactory.build(
                user=user,
                tenant=test_tenant,
            )
            db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_tenant_users.get_users_by_tenant(
            db_session, tenant_id=test_tenant.id, skip=2, limit=2
        )

        assert len(result) == 2

    async def test_get_users_by_tenant_empty(
        self,
        db_session: AsyncSession,
    ):
        """Test that non-existent tenant returns empty list."""
        result = await crud_tenant_users.get_users_by_tenant(
            db_session, tenant_id=0
        )

        assert result == []

    # ==================== get_tenants_by_user tests ====================

    async def test_get_tenants_by_user_success(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test retrieving all tenants for a user."""
        tenants = [TenantFactory.build() for _ in range(3)]
        db_session.add_all(tenants)
        await db_session.commit()

        for tenant in tenants:
            tenant_user = TenantUserFactory.build(
                user=test_user,
                tenant=tenant,
                role="member",
            )
            db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_tenant_users.get_tenants_by_user(
            db_session, user_id=test_user.id
        )

        assert len(result) == 3
        assert all(tu.user_id == test_user.id for tu in result)

    async def test_get_tenants_by_user_includes_deleted(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that get_tenants_by_user includes soft-deleted records (no is_deleted filter)."""
        tenant1 = TenantFactory.build()
        tenant2 = TenantFactory.build()
        tenant3 = TenantFactory.build()
        db_session.add_all([tenant1, tenant2, tenant3])
        await db_session.commit()

        other_user = UserFactory.build()
        db_session.add(other_user)
        await db_session.commit()

        tenant_user1 = TenantUserFactory.build(
            user=test_user,
            tenant=tenant1,
            role="member",
            is_deleted=False,
        )
        tenant_user2 = TenantUserFactory.build(
            user=test_user,
            tenant=tenant2,
            role="member",
            is_deleted=True,
        )
        tenant_user3 = TenantUserFactory.build(
            user=other_user,
            tenant=tenant3,
            role="member",
            is_deleted=True,
        )
        db_session.add_all([tenant_user1, tenant_user2, tenant_user3])
        await db_session.commit()

        result = await crud_tenant_users.get_tenants_by_user(
            db_session, user_id=test_user.id
        )

        assert len(result) == 2
        assert {tu.tenant_id for tu in result} == {tenant1.id, tenant2.id}

    async def test_get_tenants_by_user_pagination(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test pagination with skip and limit parameters."""
        tenants = [TenantFactory.build() for _ in range(5)]
        db_session.add_all(tenants)
        await db_session.commit()

        for tenant in tenants:
            tenant_user = TenantUserFactory.build(
                user=test_user,
                tenant=tenant,
            )
            db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_tenant_users.get_tenants_by_user(
            db_session, user_id=test_user.id, skip=2, limit=2
        )

        assert len(result) == 2

    async def test_get_tenants_by_user_empty(
        self,
        db_session: AsyncSession,
    ):
        """Test that non-existent user returns empty list."""
        result = await crud_tenant_users.get_tenants_by_user(
            db_session, user_id=0
        )

        assert result == []

    # ==================== create_tenant_user tests ====================

    async def test_create_tenant_user_with_schema(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creating a tenant_user with TenantUserCreate schema."""
        create_data = TenantUserCreate(
            user_id=test_user.id,
            tenant_id=test_tenant.id,
            role="admin",
        )

        result = await crud_tenant_users.create_tenant_user(
            db_session, obj_in=create_data
        )

        assert result is not None
        assert result.id is not None
        assert result.user_id == test_user.id
        assert result.tenant_id == test_tenant.id
        assert result.role == "admin"

    async def test_create_tenant_user_with_dict(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creating a tenant_user with dict input."""
        create_data = {
            "user_id": test_user.id,
            "tenant_id": test_tenant.id,
            "role": "member",
        }

        result = await crud_tenant_users.create_tenant_user(
            db_session, obj_in=create_data
        )

        assert result is not None
        assert result.id is not None
        assert result.user_id == test_user.id
        assert result.tenant_id == test_tenant.id
        assert result.role == "member"

    # ==================== update_tenant_user tests ====================

    async def test_update_tenant_user_role(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating the role of a tenant_user."""
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="member",
        )
        db_session.add(tenant_user)
        await db_session.commit()
        await db_session.refresh(tenant_user)

        original_updated_at = tenant_user.updated_at

        result = await crud_tenant_users.update_tenant_user(
            db_session,
            user_id=test_user.id,
            tenant_id=test_tenant.id,
            role="admin",
            is_deleted=False,
        )

        assert result == tenant_user
        assert result.role == "admin"
        assert result.updated_at > original_updated_at

    async def test_update_tenant_user_is_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test updating the is_deleted flag of a tenant_user."""
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="member",
            is_deleted=False,
        )
        db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_tenant_users.update_tenant_user(
            db_session,
            user_id=test_user.id,
            tenant_id=test_tenant.id,
            role="member",
            is_deleted=True,
        )

        assert result is not None
        assert result.is_deleted is True

    async def test_update_tenant_user_not_found(
        self,
        db_session: AsyncSession,
    ):
        """Test that updating a non-existent tenant_user returns None."""
        result = await crud_tenant_users.update_tenant_user(
            db_session,
            user_id=0,
            tenant_id=0,
            role="admin",
            is_deleted=False,
        )

        assert result is None
