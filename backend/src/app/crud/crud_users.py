from typing import Optional

from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.user import User
from ..schemas.user import UserCreateInternal, UserUpdate


class UserCRUD(FastCRUD[User, UserCreateInternal, UserUpdate, int, str, str]):
    """CRUD operations for User model"""

    async def get_by_email(self, db: AsyncSession, *, email: str) -> Optional[User]:
        """Get a user by email"""
        stmt = select(self.model).where(self.model.email == email)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


crud_users = UserCRUD(model=User)
