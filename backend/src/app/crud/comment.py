from typing import Optional, Union, List

from fastapi import HTTPException
from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.models.brief import Brief, BriefSection
from app.models.comment import Comment
from app.models.tracked_page import TrackedPage
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentUpdate, CommentTargetType


class CommentCRUD(FastCRUD[Comment, CommentCreate, CommentUpdate]):
    """CRUD operations for Comment model."""

    async def _validate_target(
        self, db: AsyncSession, target_type: str, target_id: int
    ) -> Union[Brief, BriefSection, TrackedPage]:
        """Validate that the target exists."""
        target_model = {
            CommentTargetType.BRIEF: Brief,
            CommentTargetType.SECTION: BriefSection,
            CommentTargetType.TRACKED_PAGE: TrackedPage,
        }.get(target_type)

        if not target_model:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid target type: {target_type}",
            )

        target = await db.get(target_model, target_id)
        if not target:
            raise HTTPException(
                status_code=404,
                detail=f"{target_type.title()} not found",
            )

        return target

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: CommentCreate, owner_id: int
    ) -> Comment:
        """Create a new comment with owner."""
        # Validate target exists
        await self._validate_target(db, obj_in.target_type, obj_in.target_id)

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id, user_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_target(
        self,
        db: AsyncSession,
        *,
        target_type: str,
        target_id: int,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Comment]:
        """Get comments by target."""
        # Validate target exists
        await self._validate_target(db, target_type, target_id)

        query = (
            select(self.model)
            .options(joinedload(self.model.user))
            .filter(
                self.model.target_type == target_type,
                self.model.target_id == target_id,
            )
            .order_by(self.model.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def get_multi_by_owner(
        self,
        db: AsyncSession,
        *,
        owner_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[Comment]:
        """Get comments by owner ID."""
        query = (
            select(self.model)
            .options(joinedload(self.model.user))
            .filter(self.model.created_by_id == owner_id)
            .order_by(self.model.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def update(
        self,
        db: AsyncSession,
        *,
        db_obj: Comment,
        obj_in: CommentUpdate,
        updated_by_id: Optional[int] = None,
    ) -> Comment:
        """Update a comment."""
        update_data = obj_in.model_dump(exclude_unset=True)
        if updated_by_id:
            update_data["updated_by_id"] = updated_by_id

        return await super().update(db, db_obj=db_obj, obj_in=update_data)


comment = CommentCRUD(Comment) 