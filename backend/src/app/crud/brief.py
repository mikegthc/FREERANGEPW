from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.seo import Brief, BriefSection
from ..schemas.brief import (
    BriefCreate,
    BriefUpdate,
    BriefSectionCreate,
    BriefSectionUpdate,
)


class BriefCRUD(BaseCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD for brief model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: BriefCreate, owner_id: int
    ) -> Brief:
        """Create a new brief with owner."""
        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_tracked_page(
        self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100
    ) -> list[Brief]:
        """Get briefs by tracked page ID."""
        query = (
            select(self.model)
            .filter(self.model.tracked_page_id == tracked_page_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_project(
        self,
        db: AsyncSession,
        *,
        project_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[Brief]:
        """Get briefs by project ID."""
        query = select(self.model).where(
            self.model.project_id == project_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_multi_by_owner(
        self,
        db: AsyncSession,
        *,
        owner_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> list[Brief]:
        """Get briefs by owner ID."""
        query = (
            select(self.model)
            .filter(self.model.created_by_id == owner_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()


class BriefSectionCRUD(BaseCRUD[BriefSection, BriefSectionCreate, BriefSectionUpdate]):
    """CRUD for brief section model."""

    async def get_by_brief(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[BriefSection]:
        """Get brief sections by brief ID."""
        query = select(self.model).where(
            self.model.brief_id == brief_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_multi_by_owner(
        self,
        db: AsyncSession,
        *,
        owner_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> list[BriefSection]:
        """Get sections by owner ID."""
        query = (
            select(self.model)
            .filter(self.model.created_by_id == owner_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()


crud_briefs = BriefCRUD(Brief)
crud_brief_sections = BriefSectionCRUD(BriefSection) 