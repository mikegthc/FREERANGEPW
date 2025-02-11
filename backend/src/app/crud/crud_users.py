from typing import Any, Literal, Optional

from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.auth.password import verify_password
from ..models.user import User
from ..schemas.user import UserCreateInternal, UserUpdate


class UserCRUD(FastCRUD[User, UserCreateInternal, UserUpdate, int, str, str]):
    """CRUD operations for User model"""

    async def get_by_email(self, db: AsyncSession, *, email: str) -> Optional[User]:
        """Get a user by email"""
        stmt = select(self.model).where(self.model.email == email)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_username(self, db: AsyncSession, *, username: str) -> Optional[User]:
        """Get a user by username"""
        stmt = select(self.model).where(self.model.username == username)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def authenticate(self, db: AsyncSession, *, email: str, password: str) -> dict[str, Any] | Literal[False]:
        """Authenticate a user by email and password."""
        user = await self.get_by_email(db=db, email=email)
        if not user:
            return False

        if not verify_password(password, user.hashed_password):
            return False

        if not user.is_active:
            return False

        return user

    async def create(self, db: AsyncSession, *, object: UserCreateInternal) -> User:
        """Create a new user."""
        db_obj = self.model(**object.model_dump())
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj


crud_users = UserCRUD(model=User)
