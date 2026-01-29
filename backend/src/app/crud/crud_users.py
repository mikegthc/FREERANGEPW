import secrets
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import not_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.auth.password import get_password_hash, verify_password
from ..core.db.crud_base import BaseCRUD
from ..models.tenant_user import TenantUser
from ..models.user import User
from ..schemas.user import UserCreateInternal, UserUpdate


class UserCRUD(BaseCRUD[User, UserCreateInternal, UserUpdate]):
    """CRUD for user model."""

    async def get(self, db: AsyncSession, id: Any, *, include_deleted: bool = False) -> User | None:
        """Get a single record by ID.

        Args:
            db: Database session
            id: Primary key value
            include_deleted: Whether to include soft-deleted records

        Returns:
            User instance if found, None otherwise
        """
        query = (
            select(self.model)
            .where(self.model.id == id)
            .options(selectinload(User.tenant_users).selectinload(TenantUser.tenant))
        )
        if not include_deleted and hasattr(self.model, "is_deleted"):
            query = query.where(not_(self.model.is_deleted))

        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_email(self, db: AsyncSession, *, email: str) -> User | None:
        """Get user by email."""
        query = select(self.model).where(self.model.email == email, self.model.is_deleted.is_(False))
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_username(self, db: AsyncSession, *, username: str) -> User | None:
        """Get user by username."""
        query = select(self.model).where(self.model.username == username, self.model.is_deleted.is_(False))
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_oauth_sub(self, db: AsyncSession, *, oauth_sub: str) -> User | None:
        """Get user by OAuth subscriber identifier."""
        query = select(self.model).where(
            self.model.oauth_sub == oauth_sub,
            # self.model.is_deleted.is_(False) # must not be restricted due to unique constraints on email!
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def authenticate(self, db: AsyncSession, *, email: str, password: str) -> User | Literal[False]:
        """Authenticate a user by email and password."""
        user = await self.get_by_email(db=db, email=email)
        if not user:
            return False

        if not verify_password(password, user.hashed_password):
            return False

        if not user.is_active:
            return False

        return user

    # TODO: delete this method when User model is fixed to have proper created_at and updated_at handling
    async def create(self, db: AsyncSession, *, obj_in: UserCreateInternal) -> User:
        """Create a new record.

        Args:
            db: Database session
            obj_in: Pydantic schema with creation data

        Returns:
            Created model instance
        """
        now = datetime.now(UTC)
        obj_data = obj_in.model_dump(exclude_unset=True)
        obj_data["updated_at"] = now
        obj_data["created_at"] = now
        db_obj = self.model(**obj_data)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def create_superuser(self, db: AsyncSession, *, obj_in: UserCreateInternal) -> User:
        """Create a new superuser."""
        obj_in_data = obj_in.model_dump()
        obj_in_data["is_superuser"] = True
        obj_in_data["role"] = "ADMIN"
        obj_in_data["is_active"] = True
        # remove created_
        now = datetime.now(UTC)
        obj_in_data["created_at"] = now
        obj_in_data["updated_at"] = now
        obj_in_data["is_deleted"] = False

        # Create a temporary user object to get its ID
        db_obj = self.model(**obj_in_data)
        db.add(db_obj)
        await db.flush()  # Get the ID without committing

        # Set the created_by_id and updated_by_id to the user's own ID
        # db_obj.created_by_id = db_obj.id
        # db_obj.updated_by_id = db_obj.id

        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    # ToDo: in case Allianz returns usernames it should be set here as well
    async def create_oauth_user(self, db: AsyncSession, *, obj_in: dict[str, Any]) -> User:
        """Create a new user from OAuth authentication.

        Args:
            db: Database session
            obj_in: User data from OAuth provider

        Returns:
            User: Created user object
        """
        # Prepare user data
        now = datetime.now()
        random_password = secrets.token_urlsafe(16)
        user_data = {
            "email": obj_in["oauth_sub"] + "@unknown.com",  # generate email from oauth sub
            "username": obj_in["oauth_sub"],  # set oauth sub as username
            "name": obj_in["name"] or "Unknown User",
            "first_name": obj_in["first_name"] or "Unknown",
            "last_name": obj_in["last_name"] or "Unknown",
            "hashed_password": get_password_hash(random_password),  # set a random password for oauth users
            "is_active": True,
            "is_superuser": False,
            "role": obj_in["role"],
            "created_at": now,
            "updated_at": now,
            "is_deleted": False,
            "oauth_sub": obj_in["oauth_sub"],
        }

        # Create user
        db_obj = self.model(**user_data)
        db.add(db_obj)
        await db.flush()

        await db.commit()
        await db.refresh(db_obj)
        return db_obj


crud_users = UserCRUD(User)
