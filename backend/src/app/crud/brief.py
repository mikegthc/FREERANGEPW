from typing import List, Optional
from datetime import datetime, UTC

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..core.db.crud_base import BaseCRUD
from ..models.seo import Brief, BriefSection
from ..schemas.brief import (
    BriefCreate,
    BriefUpdate,
    BriefSectionCreate,
    BriefSectionUpdate,
)
from ..models.tenant import Tenant
from ..models.tracked_page import TrackedPage, PageType, PageStatus


class BriefCRUD(BaseCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD for brief model."""

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: BriefCreate
    ) -> Brief:
        """Create a new brief."""
        # Verify tenant exists
        if not obj_in.tenant_id:
            raise HTTPException(status_code=400, detail="tenant_id is required")
            
        tenant_query = select(Tenant).where(Tenant.id == obj_in.tenant_id)
        tenant = (await db.execute(tenant_query)).scalar_one_or_none()
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")

        # Extract URL and exclude it from obj_data
        url = obj_in.url
        obj_data = obj_in.model_dump(exclude={'url'})
        
        # Create brief without URL
        db_obj = self.model(**obj_data)
        
        # Set created_at with timezone
        now = datetime.now(UTC)
        db_obj.created_at = now
        db_obj.updated_at = now
        
        # Set created_by_id if not provided
        if not db_obj.created_by_id:
            raise HTTPException(status_code=400, detail="created_by_id is required")
        
        # Add to session and flush to get ID
        db.add(db_obj)
        await db.flush()
        
        # Set URL if provided
        if url:
            # Create tracked page directly
            page = TrackedPage(
                main_url=url,
                brief_id=db_obj.id,
                language=db_obj.language,
                page_type=PageType.LANDING,
                status=PageStatus.ACTIVE,
                tenant_id=tenant.id,
                created_by_id=db_obj.created_by_id  # Set the same creator
            )
            db.add(page)
            
        await db.commit()
        
        # Refresh with eager loading
        stmt = (
            select(self.model)
            .options(selectinload(self.model.tracked_pages))
            .where(self.model.id == db_obj.id)
        )
        result = await db.execute(stmt)
        return result.scalar_one()

    async def get_by_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """Get briefs by tenant."""
        query = select(self.model).where(
            self.model.tenant_id == tenant_id,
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