"""Tests for UserCRUD operations.

This module tests the User repository layer including the overridden get() method with eager loading, authentication
methods, and user creation variants.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.auth.password import get_password_hash
from src.app.crud.crud_users import crud_users
from src.app.models.enums import UserRole
from src.app.models.user import User
from src.app.schemas.user import UserCreateInternal, UserUpdate
from tests.factories.user import TenantFactory, TenantUserFactory, UserFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDGet:
    """Tests for UserCRUD.get() method with eager loading."""

    async def test_get_user_by_id(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get() returns a user by ID."""
        result = await crud_users.get(db_session, test_user.id)

        assert result is not None
        assert result.id == test_user.id
        assert result.email == test_user.email

    async def test_get_nonexistent_user_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that get() returns None for nonexistent ID."""
        result = await crud_users.get(db_session, 0)

        assert result is None

    async def test_get_excludes_soft_deleted_by_default(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get() excludes soft-deleted users by default."""
        test_user.is_deleted = True
        await db_session.commit()

        result = await crud_users.get(db_session, test_user.id)

        assert result is None

    async def test_get_includes_soft_deleted_when_flagged(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get() returns soft-deleted users with include_deleted=True."""
        test_user.is_deleted = True
        await db_session.commit()

        result = await crud_users.get(db_session, test_user.id, include_deleted=True)

        assert result is not None
        assert result.id == test_user.id
        assert result.is_deleted is True

    async def test_get_eager_loads_tenant_users(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_tenant,
    ):
        """Test that get() eager loads tenant_users relationship."""
        # Create tenant_user relationship
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="admin",
        )
        db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_users.get(db_session, test_user.id)

        assert result is not None
        # Accessing tenant_users should not trigger additional queries
        assert len(result.tenant_users) == 1
        assert result.tenant_users[0].tenant_id == test_tenant.id

    async def test_get_eager_loads_tenants_via_tenant_users(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_tenant,
    ):
        """Test that get() eager loads tenant through tenant_users.tenant."""
        tenant_user = TenantUserFactory.build(
            user=test_user,
            tenant=test_tenant,
            role="member",
        )
        db_session.add(tenant_user)
        await db_session.commit()

        result = await crud_users.get(db_session, test_user.id)

        assert result is not None
        # Should be able to access tenant without additional queries
        assert result.tenant_users[0].tenant is not None
        assert result.tenant_users[0].tenant.id == test_tenant.id
        assert result.tenant_users[0].tenant.name == test_tenant.name

    async def test_get_with_multiple_tenant_users(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test get() with user having multiple tenant associations."""
        tenant1 = TenantFactory.build(name="Tenant One")
        tenant2 = TenantFactory.build(name="Tenant Two")
        db_session.add_all([tenant1, tenant2])
        await db_session.commit()

        tu1 = TenantUserFactory.build(user=test_user, tenant=tenant1, role="admin")
        tu2 = TenantUserFactory.build(user=test_user, tenant=tenant2, role="member")
        db_session.add_all([tu1, tu2])
        await db_session.commit()

        result = await crud_users.get(db_session, test_user.id)

        assert result is not None
        assert len(result.tenant_users) == 2
        tenant_ids = {tu.tenant_id for tu in result.tenant_users}
        assert tenant_ids == {tenant1.id, tenant2.id}


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDGetByEmail:
    """Tests for UserCRUD.get_by_email() method."""

    async def test_get_by_email_success(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get_by_email() returns user by email."""
        result = await crud_users.get_by_email(db_session, email=test_user.email)

        assert result is not None
        assert result.id == test_user.id
        assert result.email == test_user.email

    async def test_get_by_email_nonexistent(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_email() returns None for nonexistent email."""
        result = await crud_users.get_by_email(
            db_session, email="nonexistent@example.com"
        )

        assert result is None

    async def test_get_by_email_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get_by_email() excludes soft-deleted users."""
        original_email = test_user.email
        test_user.is_deleted = True
        await db_session.commit()

        result = await crud_users.get_by_email(db_session, email=original_email)

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDGetByUsername:
    """Tests for UserCRUD.get_by_username() method."""

    async def test_get_by_username_success(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get_by_username() returns user by username."""
        result = await crud_users.get_by_username(
            db_session, username=test_user.username
        )

        assert result is not None
        assert result.id == test_user.id
        assert result.username == test_user.username

    async def test_get_by_username_nonexistent(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_username() returns None for nonexistent username."""
        result = await crud_users.get_by_username(
            db_session, username="nonexistent_user"
        )

        assert result is None

    async def test_get_by_username_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that get_by_username() excludes soft-deleted users."""
        original_username = test_user.username
        test_user.is_deleted = True
        await db_session.commit()

        result = await crud_users.get_by_username(
            db_session, username=original_username
        )

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDGetByOAuthSub:
    """Tests for UserCRUD.get_by_oauth_sub() method.

    IMPORTANT: This method intentionally does NOT filter soft-deleted records
    due to unique constraints on email. This is critical for OAuth re-registration.
    """

    async def test_get_by_oauth_sub_success(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_oauth_sub() returns user by OAuth sub."""
        user = UserFactory.build(oauth_sub="oauth_12345")
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.get_by_oauth_sub(db_session, oauth_sub="oauth_12345")

        assert result is not None
        assert result.oauth_sub == "oauth_12345"

    async def test_get_by_oauth_sub_nonexistent(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_oauth_sub() returns None for nonexistent oauth_sub."""
        result = await crud_users.get_by_oauth_sub(
            db_session, oauth_sub="nonexistent_sub"
        )

        assert result is None

    async def test_get_by_oauth_sub_returns_soft_deleted(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_oauth_sub() returns soft-deleted users.

        This is the key difference from other getters - it must return deleted
        users to handle unique constraint violations during OAuth re-registration.
        """
        user = UserFactory.build(oauth_sub="oauth_deleted_user", is_deleted=True)
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.get_by_oauth_sub(
            db_session, oauth_sub="oauth_deleted_user"
        )

        assert result is not None
        assert result.oauth_sub == "oauth_deleted_user"
        assert result.is_deleted is True

    async def test_get_by_oauth_sub_null_oauth_sub(
        self,
        db_session: AsyncSession,
    ):
        """Test that get_by_oauth_sub() handles users without oauth_sub."""
        # test_user typically has no oauth_sub
        result = await crud_users.get_by_oauth_sub(db_session, oauth_sub="any_sub")

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDAuthenticate:
    """Tests for UserCRUD.authenticate() method."""

    async def test_authenticate_success(
        self,
        db_session: AsyncSession,
    ):
        """Test successful authentication with correct credentials."""
        password = "correct_password123"
        user = UserFactory.build(
            hashed_password=get_password_hash(password),
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.authenticate(
            db_session, email=user.email, password=password
        )

        assert result is not False
        assert result.id == user.id

    async def test_authenticate_wrong_password(
        self,
        db_session: AsyncSession,
    ):
        """Test authentication fails with wrong password."""
        password = "correct_password123"
        user = UserFactory.build(
            hashed_password=get_password_hash(password),
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.authenticate(
            db_session, email=user.email, password="wrong_password"
        )

        assert result is False

    async def test_authenticate_inactive_user(
        self,
        db_session: AsyncSession,
    ):
        """Test authentication fails for inactive user."""
        password = "correct_password123"
        user = UserFactory.build(
            hashed_password=get_password_hash(password),
            is_active=False,
        )
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.authenticate(
            db_session, email=user.email, password=password
        )

        assert result is False

    async def test_authenticate_nonexistent_user(
        self,
        db_session: AsyncSession,
    ):
        """Test authentication fails for nonexistent user."""
        result = await crud_users.authenticate(
            db_session, email="nonexistent@example.com", password="any_password"
        )

        assert result is False

    async def test_authenticate_soft_deleted_user(
        self,
        db_session: AsyncSession,
    ):
        """Test authentication fails for soft-deleted user."""
        password = "correct_password123"
        user = UserFactory.build(
            hashed_password=get_password_hash(password),
            is_active=True,
            is_deleted=True,
        )
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.authenticate(
            db_session, email=user.email, password=password
        )

        # Should fail because get_by_email filters soft-deleted
        assert result is False

    async def test_authenticate_returns_user_object(
        self,
        db_session: AsyncSession,
    ):
        """Test that successful authentication returns User object, not True."""
        password = "test_password"
        user = UserFactory.build(
            hashed_password=get_password_hash(password),
            is_active=True,
        )
        db_session.add(user)
        await db_session.commit()

        result = await crud_users.authenticate(
            db_session, email=user.email, password=password
        )

        assert isinstance(result, User)
        assert result.email == user.email


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDCreateSuperuser:
    """Tests for UserCRUD.create_superuser() method."""

    async def test_create_superuser_sets_flags(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_superuser() sets is_superuser=True and role=ADMIN."""
        user_data = UserCreateInternal(
            email="superuser@example.com",
            username="superuser",
            name="Super User",
            hashed_password=get_password_hash("password"),
        )

        result = await crud_users.create_superuser(db_session, obj_in=user_data)

        assert result is not None
        assert result.id is not None
        assert result.is_superuser is True
        assert result.role == UserRole.ADMIN
        assert result.is_active is True
        assert result.is_deleted is False

    async def test_create_superuser_sets_timestamps(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_superuser() sets created_at and updated_at."""
        user_data = UserCreateInternal(
            email="superuser2@example.com",
            username="superuser2",
            name="Super User 2",
            hashed_password=get_password_hash("password"),
        )

        result = await crud_users.create_superuser(db_session, obj_in=user_data)

        assert result.created_at is not None
        assert result.updated_at is not None
        # created_at and updated_at should be approximately equal at creation
        assert abs((result.updated_at - result.created_at).total_seconds()) < 1

    async def test_create_superuser_preserves_user_data(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_superuser() preserves input user data."""
        user_data = UserCreateInternal(
            email="admin@example.com",
            username="admin_user",
            name="Admin User",
            first_name="Admin",
            last_name="User",
            hashed_password=get_password_hash("secure_password"),
        )

        result = await crud_users.create_superuser(db_session, obj_in=user_data)

        assert result.email == "admin@example.com"
        assert result.username == "admin_user"
        assert result.name == "Admin User"
        assert result.first_name == "Admin"
        assert result.last_name == "User"

    async def test_create_superuser_is_persisted(
        self,
        db_session: AsyncSession,
    ):
        """Test that created superuser is persisted in database."""
        user_data = UserCreateInternal(
            email="persisted_admin@example.com",
            username="persisted_admin",
            name="Persisted Admin",
            hashed_password=get_password_hash("password"),
        )

        created = await crud_users.create_superuser(db_session, obj_in=user_data)

        # Fetch from database to verify persistence
        fetched = await crud_users.get(db_session, created.id)

        assert fetched is not None
        assert fetched.id == created.id
        assert fetched.is_superuser is True
        assert fetched.role == UserRole.ADMIN


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDCreateOAuthUser:
    """Tests for UserCRUD.create_oauth_user() method."""

    async def test_create_oauth_user_generates_email_from_sub(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() generates email from oauth_sub."""
        oauth_data = {
            "oauth_sub": "oauth_user_123",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result is not None
        assert result.email == "oauth_user_123@unknown.com"

    async def test_create_oauth_user_sets_username_from_sub(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() sets username from oauth_sub."""
        oauth_data = {
            "oauth_sub": "oauth_user_456",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.username == "oauth_user_456"

    async def test_create_oauth_user_stores_oauth_sub(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() stores oauth_sub correctly."""
        oauth_data = {
            "oauth_sub": "oauth_sub_789",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.oauth_sub == "oauth_sub_789"

    async def test_create_oauth_user_generates_random_password(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() generates a hashed password."""
        oauth_data = {
            "oauth_sub": "oauth_pwd_test",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.hashed_password is not None
        assert len(result.hashed_password) > 20  # bcrypt hashes are long

    async def test_create_oauth_user_sets_default_flags(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() sets correct default flags."""
        oauth_data = {
            "oauth_sub": "oauth_flags_test",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.is_active is True
        assert result.is_superuser is False
        assert result.is_deleted is False

    async def test_create_oauth_user_uses_provided_role(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() uses provided role."""
        oauth_data = {
            "oauth_sub": "oauth_role_test",
            "name": "OAuth Admin",
            "first_name": "OAuth",
            "last_name": "Admin",
            "role": UserRole.ADMIN,
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.role == UserRole.ADMIN

    async def test_create_oauth_user_handles_missing_names(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() handles None values for names."""
        oauth_data = {
            "oauth_sub": "oauth_no_names",
            "name": None,
            "first_name": None,
            "last_name": None,
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.name == "Unknown User"
        assert result.first_name == "Unknown"
        assert result.last_name == "Unknown"

    async def test_create_oauth_user_sets_timestamps(
        self,
        db_session: AsyncSession,
    ):
        """Test that create_oauth_user() sets timestamps."""
        oauth_data = {
            "oauth_sub": "oauth_timestamps",
            "name": "OAuth User",
            "first_name": "OAuth",
            "last_name": "User",
            "role": "VIEWER",
        }

        result = await crud_users.create_oauth_user(db_session, obj_in=oauth_data)

        assert result.created_at is not None
        assert result.updated_at is not None


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDInheritedMethods:
    """Tests for inherited BaseCRUD methods on UserCRUD.

    These tests verify that BaseCRUD methods work correctly with User model.
    """

    async def test_create_user(
        self,
        db_session: AsyncSession,
    ):
        """Test create() method from BaseCRUD."""
        password_hash = get_password_hash("password")
        user_data = UserCreateInternal(
            email="newuser@example.com",
            username="newuser",
            name="New User",
            hashed_password=password_hash,
        )

        result = await crud_users.create(db_session, obj_in=user_data)

        assert result is not None
        assert result.id is not None
        assert result.email == "newuser@example.com"
        assert result.username == "newuser"
        assert result.hashed_password == password_hash

    async def test_update_user(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test update() method from BaseCRUD."""
        update_data = UserUpdate(name="Updated Name", first_name="Updated")

        result = await crud_users.update(
            db_session, db_obj=test_user, obj_in=update_data
        )

        assert result.name == "Updated Name"
        assert result.first_name == "Updated"
        # Email should remain unchanged
        assert result.email == test_user.email

    async def test_delete_user_soft(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test soft delete via delete() method."""
        user_id = test_user.id

        result = await crud_users.delete(db_session, id=user_id)

        assert result is not None
        assert result.is_deleted is True

        # Should not be found without include_deleted
        fetched = await crud_users.get(db_session, user_id)
        assert fetched is None

    async def test_get_multi_users(
        self,
        db_session: AsyncSession,
    ):
        """Test get_multi() method from BaseCRUD."""
        users = [UserFactory.build() for _ in range(3)]
        for user in users:
            db_session.add(user)
        await db_session.commit()

        result = await crud_users.get_multi(db_session)

        assert len(result) >= 3

    async def test_exists_user(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test exists() method from BaseCRUD."""
        result = await crud_users.exists(db_session, test_user.id)

        assert result is True

    async def test_count_users(
        self,
        db_session: AsyncSession,
    ):
        """Test count() method from BaseCRUD."""
        users = [UserFactory.build() for _ in range(3)]
        for user in users:
            db_session.add(user)
        await db_session.commit()

        result = await crud_users.count(db_session)

        assert result >= 3


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDSoftDeleteBehavior:
    """Tests verifying soft delete behavior across all getter methods."""

    async def test_soft_delete_comparison_get_by_email_vs_oauth(
        self,
        db_session: AsyncSession,
    ):
        """Compare soft delete handling between get_by_email and get_by_oauth_sub."""
        user = UserFactory.build(
            email="compare@example.com",
            oauth_sub="compare_oauth_sub",
            is_deleted=True,
        )
        db_session.add(user)
        await db_session.commit()

        # get_by_email should NOT find soft-deleted user
        result_email = await crud_users.get_by_email(
            db_session, email="compare@example.com"
        )
        assert result_email is None

        # get_by_oauth_sub SHOULD find soft-deleted user
        result_oauth = await crud_users.get_by_oauth_sub(
            db_session, oauth_sub="compare_oauth_sub"
        )
        assert result_oauth is not None
        assert result_oauth.is_deleted is True

    async def test_soft_delete_get_methods_consistency(
        self,
        db_session: AsyncSession,
    ):
        """Test consistency of soft delete filtering across standard get methods."""
        user = UserFactory.build(
            email="consistent@example.com",
            username="consistent_user",
            is_deleted=True,
        )
        db_session.add(user)
        await db_session.commit()

        # All standard getters should exclude soft-deleted
        assert await crud_users.get(db_session, user.id) is None
        assert (
            await crud_users.get_by_email(db_session, email="consistent@example.com")
            is None
        )
        assert (
            await crud_users.get_by_username(db_session, username="consistent_user")
            is None
        )

        # But get with include_deleted should find it
        assert (
            await crud_users.get(db_session, user.id, include_deleted=True) is not None
        )


@pytest.mark.asyncio
@pytest.mark.crud
class TestUserCRUDEdgeCases:
    """Tests for edge cases and error conditions."""

    async def test_create_user_duplicate_email_fails(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that creating user with duplicate email fails."""
        user_data = UserCreateInternal(
            email=test_user.email,  # Duplicate email
            username="different_username",
            name="Different Name",
            hashed_password=get_password_hash("password"),
        )

        with pytest.raises(Exception):  # IntegrityError
            await crud_users.create(db_session, obj_in=user_data)

    async def test_create_user_duplicate_username_fails(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test that creating user with duplicate username fails."""
        user_data = UserCreateInternal(
            email="different@example.com",
            username=test_user.username,  # Duplicate username
            name="Different Name",
            hashed_password=get_password_hash("password"),
        )

        with pytest.raises(Exception):  # IntegrityError
            await crud_users.create(db_session, obj_in=user_data)

    async def test_authenticate_empty_password(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        """Test authentication with empty password fails."""
        result = await crud_users.authenticate(
            db_session, email=test_user.email, password=""
        )

        assert result is False

    async def test_get_by_email_empty_string(
        self,
        db_session: AsyncSession,
    ):
        """Test get_by_email with empty string returns None."""
        result = await crud_users.get_by_email(db_session, email="")

        assert result is None

    async def test_get_by_username_empty_string(
        self,
        db_session: AsyncSession,
    ):
        """Test get_by_username with empty string returns None."""
        result = await crud_users.get_by_username(db_session, username="")

        assert result is None
