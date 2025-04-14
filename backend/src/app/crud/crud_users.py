from typing import Any, Literal, Optional
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.auth.password import verify_password
from ..core.db.crud_base import BaseCRUD
from ..models.user import User
from ..models.tenant_user import TenantUser
from ..schemas.user import UserCreateInternal, UserUpdate
from sqlalchemy import not_

class UserCRUD(BaseCRUD[User, UserCreateInternal, UserUpdate]):
    """CRUD for user model."""
    async def get(
        self,
        db: AsyncSession,
        id: Any,
        *,
        include_deleted: bool = False
    ) -> Optional[User]:
        """
        Get a single record by ID.
        
        Args:
            db: Database session
            id: Primary key value
            include_deleted: Whether to include soft-deleted records
        
        Returns:
            User instance if found, None otherwise
        """
        query = select(self.model).where(self.model.id == id).options(selectinload(User.tenant_users).selectinload(TenantUser.tenant))
        if not include_deleted and hasattr(self.model, "is_deleted"):
            query = query.where(not_(self.model.is_deleted))
        
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_email(self, db: AsyncSession, *, email: str) -> Optional[User]:
        """Get user by email."""
        query = select(self.model).where(
            self.model.email == email,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_username(self, db: AsyncSession, *, username: str) -> Optional[User]:
        """Get user by username."""
        query = select(self.model).where(
            self.model.username == username,
            self.model.is_deleted.is_(False)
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

    async def create_superuser(self, db: AsyncSession, *, obj_in: UserCreateInternal) -> User:
        """Create a new superuser."""
        obj_in_data = obj_in.model_dump()
        obj_in_data["is_superuser"] = True
        obj_in_data["role"] = "ADMIN"
        obj_in_data["is_active"] = True
        now = datetime.now()
        obj_in_data["created_at"] = now
        obj_in_data["updated_at"] = now
        obj_in_data["is_deleted"] = False
        
        # Create a temporary user object to get its ID
        db_obj = self.model(**obj_in_data)
        db.add(db_obj)
        await db.flush()  # Get the ID without committing
        
        # Set the created_by_id and updated_by_id to the user's own ID
        db_obj.created_by_id = db_obj.id
        db_obj.updated_by_id = db_obj.id
        
        await db.commit()
        await db.refresh(db_obj)
        return db_obj


crud_users = UserCRUD(User)
