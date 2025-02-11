from typing import Optional

from fastapi import HTTPException
from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.brief import Brief, BriefSection
from app.schemas.brief import (
    BriefCreate,
    BriefUpdate,
    BriefSectionCreate,
    BriefSectionUpdate,
)


class BriefCRUD(FastCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD operations for Brief model."""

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


class BriefSectionCRUD(FastCRUD[BriefSection, BriefSectionCreate, BriefSectionUpdate]):
    """CRUD operations for BriefSection model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: BriefSectionCreate, owner_id: int
    ) -> BriefSection:
        """Create a new brief section with owner."""
        # First check if brief exists
        brief = await db.get(Brief, obj_in.brief_id)
        if not brief:
            raise HTTPException(status_code=404, detail="Brief not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_brief(
        self, db: AsyncSession, *, brief_id: int, skip: int = 0, limit: int = 100
    ) -> list[BriefSection]:
        """Get sections by brief ID."""
        query = (
            select(self.model)
            .filter(self.model.brief_id == brief_id)
            .offset(skip)
            .limit(limit)
        )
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


brief = BriefCRUD(Brief)
brief_section = BriefSectionCRUD(BriefSection) 