from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import AuditableCRUD
from ..models.comment import Comment
from ..schemas.comment import CommentCreate, CommentUpdate


class CommentCRUD(AuditableCRUD[Comment, CommentCreate, CommentUpdate]):
    """CRUD operations for Comment model with audit trail."""

    async def get_by_brief(self, db: AsyncSession, *, brief_id: int, skip: int = 0, limit: int = 100) -> List[Comment]:
        """Get all comments for a brief"""
        stmt = (
            select(self.model)
            .where(
                self.model.brief_id == brief_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_section(self, db: AsyncSession, *, section_id: int, skip: int = 0, limit: int = 100) -> List[Comment]:
        """Get all comments for a brief section"""
        stmt = (
            select(self.model)
            .where(
                self.model.section_id == section_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_tracked_page(self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100) -> List[Comment]:
        """Get all comments for a tracked page"""
        stmt = (
            select(self.model)
            .where(
                self.model.tracked_page_id == tracked_page_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_user(self, db: AsyncSession, *, user_id: int, skip: int = 0, limit: int = 100) -> List[Comment]:
        """Get all comments by a user"""
        stmt = (
            select(self.model)
            .where(
                self.model.user_id == user_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()


# Create CRUD instance
crud_comments = CommentCRUD(model=Comment) 