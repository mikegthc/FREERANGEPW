"""Tests for BaseCRUD operations using User model."""

from datetime import UTC, datetime
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.schemas.seo import TenantCreate, TenantUpdate, TenantUpdate
from src.app.schemas.user import UserCreateInternal, UserUpdate
from tests.factories.user import UserFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDGet:
    """Tests for BaseCRUD.get() method."""

    async def test_get_existing_record(self, db_session: AsyncSession, test_user: User):
        """Test that get() returns an existing record."""

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get(db_session, test_user.id)

        assert result is not None
        assert result.id == test_user.id
        assert result.email == test_user.email

    async def test_get_nonexistent_record(self, db_session: AsyncSession):
        """Test that get() returns None for nonexistent ID."""
        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get(db_session, 99999)

        assert result is None

    async def test_get_soft_deleted_excluded_by_default(self, db_session: AsyncSession, test_user: User):
        """Test that get() excludes soft-deleted records by default."""
        test_user.is_deleted = True
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get(db_session, test_user.id)

        assert result is None

    async def test_get_soft_deleted_with_include_deleted(self, db_session: AsyncSession, test_user: User):
        """Test that get() returns soft-deleted records when include_deleted=True."""
        test_user.is_deleted = True
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get(db_session, test_user.id, include_deleted=True)

        assert result is not None
        assert result.id == test_user.id
        assert result.is_deleted is True


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDGetMulti:
    """Tests for BaseCRUD.get_multi() method."""

    async def test_get_multi_returns_all(self, db_session: AsyncSession):
        """Test that get_multi() returns multiple records."""
        users = [UserFactory.build() for _ in range(3)]
        for user in users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get_multi(db_session)

        assert len(result) == 3

    async def test_get_multi_pagination(self, db_session: AsyncSession):
        """Test that get_multi() respects skip and limit parameters."""
        users = [UserFactory.build() for _ in range(5)]
        for user in users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)

        # Test skip
        result_skip = await crud.get_multi(db_session, skip=2)
        assert len(result_skip) == 3

        # Test limit
        result_limit = await crud.get_multi(db_session, limit=2)
        assert len(result_limit) == 2

        # Test skip and limit together
        result_both = await crud.get_multi(db_session, skip=1, limit=2)
        assert len(result_both) == 2

    async def test_get_multi_excludes_soft_deleted(self, db_session: AsyncSession):
        """Test that get_multi() excludes soft-deleted records by default."""
        active_users = [UserFactory.build() for _ in range(2)]
        deleted_users = [UserFactory.build(is_deleted=True) for _ in range(2)]

        for user in active_users + deleted_users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get_multi(db_session)

        assert len(result) == 2
        for user in result:
            assert user.is_deleted is False

    async def test_get_multi_include_deleted(self, db_session: AsyncSession):
        """Test that get_multi() includes soft-deleted records when flagged."""
        active_users = [UserFactory.build() for _ in range(2)]
        deleted_users = [UserFactory.build(is_deleted=True) for _ in range(2)]

        for user in active_users + deleted_users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.get_multi(db_session, include_deleted=True)

        assert len(result) == 4


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDCreate:
    """Tests for BaseCRUD.create() method."""

    async def test_create_record(self, db_session: AsyncSession):
        """Test that create() creates and returns a model instance."""
        crud = BaseCRUD[Tenant, TenantCreate, TenantUpdate](Tenant)
        tenant_data = TenantCreate(
            name="New Tenant",
            description="A description for the new tenant",
        )

        result = await crud.create(db_session, obj_in=tenant_data)

        assert result is not None
        assert result.id is not None
        assert result.name == tenant_data.name
        assert result.description == tenant_data.description

        # Verify it's actually in the database
        fetched = await crud.get(db_session, result.id)
        assert fetched is not None
        assert fetched.description == result.description
        assert fetched.name == result.name


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDUpdate:
    """Tests for BaseCRUD.update() method."""

    async def test_update_with_pydantic_schema(self, db_session: AsyncSession, test_user: User):
        """Test that update() works with a Pydantic schema."""

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        update_data = UserUpdate(name="Updated Name", email="updated@example.com")

        result = await crud.update(db_session, db_obj=test_user, obj_in=update_data)

        assert result.name == "Updated Name"
        assert result.email == "updated@example.com"

    async def test_update_with_dict(self, db_session: AsyncSession, test_user: User):
        """Test that update() works with a dict."""

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        update_data = {"name": "Dict Updated Name"}

        result = await crud.update(db_session, db_obj=test_user, obj_in=update_data)

        assert result.name == "Dict Updated Name"

    async def test_update_only_specified_fields(self, db_session: AsyncSession, test_user: User):
        """Test that update() only modifies specified fields."""

        original_username = test_user.username
        original_email = test_user.email

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        update_data = UserUpdate(name="Only Name Changed")

        result = await crud.update(db_session, db_obj=test_user, obj_in=update_data)

        assert result.name == "Only Name Changed"
        assert result.username == original_username
        assert result.email == original_email


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDDelete:
    """Tests for BaseCRUD.delete() method."""

    async def test_soft_delete(self, db_session: AsyncSession, test_user: User):
        """Test that delete() performs soft delete by default."""

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.delete(db_session, id=test_user.id)

        assert result is not None
        assert result.is_deleted is True

        # Should not be found without include_deleted
        fetched = await crud.get(db_session, test_user.id)
        assert fetched is None

        # Should be found with include_deleted
        fetched_with_deleted = await crud.get(db_session, test_user.id, include_deleted=True)
        assert fetched_with_deleted is not None

    async def test_hard_delete(self, db_session: AsyncSession, test_user: User):
        """Test that delete() with hard_delete=True physically removes the record."""
        user_id = test_user.id

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.delete(db_session, id=user_id, hard_delete=True)

        assert result is not None

        # Should not be found even with include_deleted
        fetched = await crud.get(db_session, user_id, include_deleted=True)
        assert fetched is None

    async def test_delete_nonexistent(self, db_session: AsyncSession):
        """Test that delete() returns None for nonexistent ID."""
        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.delete(db_session, id=0)

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDExists:
    """Tests for BaseCRUD.exists() method."""

    async def test_exists_true_for_existing(self, db_session: AsyncSession, test_user: User):
        """Test that exists() returns True for existing record."""

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.exists(db_session, test_user.id)

        assert result is True

    async def test_exists_false_for_nonexistent(self, db_session: AsyncSession):
        """Test that exists() returns False for nonexistent ID."""
        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.exists(db_session, 0)

        assert result is False

    async def test_exists_false_for_soft_deleted(self, db_session: AsyncSession):
        """Test that exists() returns False for soft-deleted records by default."""
        user = UserFactory.build(is_deleted=True)
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.exists(db_session, user.id)

        assert result is False

    async def test_exists_true_for_soft_deleted_with_flag(self, db_session: AsyncSession):
        """Test that exists() returns True for soft-deleted records when flagged."""
        user = UserFactory.build(is_deleted=True)
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.exists(db_session, user.id, include_deleted=True)

        assert result is True


@pytest.mark.asyncio
@pytest.mark.crud
class TestBaseCRUDCount:
    """Tests for BaseCRUD.count() method."""

    async def test_count_records(self, db_session: AsyncSession):
        """Test that count() returns the correct count."""
        users = [UserFactory.build() for _ in range(3)]
        for user in users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.count(db_session)

        assert result == 3

    async def test_count_excludes_soft_deleted(self, db_session: AsyncSession):
        """Test that count() excludes soft-deleted records by default."""
        active_users = [UserFactory.build() for _ in range(2)]
        deleted_users = [UserFactory.build(is_deleted=True) for _ in range(3)]

        for user in active_users + deleted_users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.count(db_session)

        assert result == 2

    async def test_count_includes_soft_deleted_with_flag(self, db_session: AsyncSession):
        """Test that count() includes soft-deleted records when flagged."""
        active_users = [UserFactory.build() for _ in range(2)]
        deleted_users = [UserFactory.build(is_deleted=True) for _ in range(3)]

        for user in active_users + deleted_users:
            db_session.add(user)
        await db_session.commit()

        crud = BaseCRUD[User, UserCreateInternal, UserUpdate](User)
        result = await crud.count(db_session, include_deleted=True)

        assert result == 5
