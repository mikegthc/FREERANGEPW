"""CRUD operations for TrackedPage model."""
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException

from ..core.db.crud_base import BaseCRUD
from ..models.tracked_page import TrackedPage
from ..models.tenant import Tenant
from ..schemas.tracked_page import TrackedPageCreate, TrackedPageUpdate


class TrackedPageCRUD(BaseCRUD[TrackedPage, TrackedPageCreate, TrackedPageUpdate]):
    """CRUD for tracked page model."""

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: TrackedPageCreate
    ) -> TrackedPage:
        """Create a new tracked page."""
        # Verify tenant exists
        tenant_query = select(Tenant).where(Tenant.id == obj_in.tenant_id)
        tenant = (await db.execute(tenant_query)).scalar_one_or_none()
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")

        # Create tracked page
        db_obj = self.model(**obj_in.model_dump())
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[TrackedPage]:
        """Get tracked pages by tenant."""
        query = select(self.model).where(
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_tenant_and_id(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        id: int
    ) -> Optional[TrackedPage]:
        """Get tracked page by ID and tenant ID."""
        query = select(self.model).where(
            self.model.id == id,
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_url(
        self,
        db: AsyncSession,
        *,
        url: str,
        tenant_id: int
    ) -> Optional[TrackedPage]:
        """Get tracked page by URL and tenant ID."""
        query = select(self.model).where(
            self.model.main_url == url,
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()


crud_tracked_pages = TrackedPageCRUD(TrackedPage) 