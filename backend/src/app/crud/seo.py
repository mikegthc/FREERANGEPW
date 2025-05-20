"""CRUD operations for SEO models."""
from typing import Optional, List
from datetime import datetime, UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from sqlalchemy.orm import selectinload

from ..core.db.crud_base import BaseCRUD
from ..core.config import settings
from ..models.tenant import Tenant
from ..models.tracked_page import TrackedPage
from ..models.seo import (
    Brief, Keyword, 
    BriefKeyword
)
from ..models.enums import PageType, PageStatus, CountryEnum, LanguageEnum
from ..schemas.seo import (
    TenantCreateDB, TenantUpdate,
    TrackedPageCreate, TrackedPageUpdate,
    BriefCreateDB, BriefUpdate
)


class TenantCRUD(BaseCRUD[Tenant, TenantCreateDB, TenantUpdate]):
    """CRUD for tenant model."""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Optional[Tenant]:
        """Get tenant by name."""
        query = select(self.model).where(
            self.model.name == name,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_domain(self, db: AsyncSession, *, domain: str) -> Optional[Tenant]:
        """Get tenant by domain."""
        query = select(self.model).where(
            self.model.domain == domain,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()


class BriefCRUD(BaseCRUD[Brief, BriefCreateDB, BriefUpdate]):
    """CRUD for brief model."""

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: BriefCreateDB
    ) -> Brief:
        """Create a new brief."""
        # Get tenant to verify it exists
        tenant_query = select(Tenant).where(Tenant.id == obj_in.tenant_id)
        tenant = (await db.execute(tenant_query)).scalar_one_or_none()
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")

        # Extract URL and exclude it from obj_data
        url = obj_in.url
        obj_data = obj_in.model_dump(exclude={'url'})
        
        # set defult scoring weights
        if "brief_metadata" not in obj_data:
            obj_data["brief_metadata"] = {}
        obj_data["brief_metadata"]["keyword_scoring_weights"] = settings.KEYWORD_SCORING_WEIGHTS
        
        # Create brief without URL
        db_obj = self.model(**obj_data)
        
        # Set created_at with timezone
        now = datetime.now(UTC)
        db_obj.created_at = now
        db_obj.updated_at = now
        
        # Add to session and flush to get ID
        db.add(db_obj)
        await db.flush()
        
        # Set URL if provided
        if url:
            # Create tracked page directly
            from ..models.tracked_page import TrackedPage
            page = TrackedPage(
                main_url=url,
                brief_id=db_obj.id,
                language=db_obj.language,
                page_type=PageType.LANDING,
                status=PageStatus.ACTIVE,
                tenant_id=tenant.id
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


crud_tenants = TenantCRUD(Tenant)
crud_briefs = BriefCRUD(Brief) 