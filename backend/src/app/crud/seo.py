"""CRUD operations for SEO models."""
from typing import Optional, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.tenant import Tenant
from ..models.seo import (
    Brief, Project, TrackedPage,
    Keyword, BriefKeyword
)
from ..schemas.seo import (
    TenantCreateDB, TenantUpdate,
    ProjectCreate, ProjectUpdate,
    TrackedPageCreate, TrackedPageUpdate,
    BriefCreate, BriefUpdate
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


class ProjectCRUD(BaseCRUD[Project, ProjectCreate, ProjectUpdate]):
    """CRUD for project model."""

    async def get_by_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """Get projects by tenant."""
        query = select(self.model).where(
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()


class TrackedPageCRUD(BaseCRUD[TrackedPage, TrackedPageCreate, TrackedPageUpdate]):
    """CRUD for tracked page model."""

    async def get_by_url(self, db: AsyncSession, *, url: str) -> Optional[TrackedPage]:
        """Get tracked page by URL."""
        query = select(self.model).where(
            self.model.main_url == url,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_brief(self, db: AsyncSession, *, brief_id: int) -> Optional[TrackedPage]:
        """Get tracked page by brief ID."""
        query = select(self.model).where(
            self.model.brief_id == brief_id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """Get tracked pages by tenant."""
        query = select(self.model).where(
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()


class BriefCRUD(BaseCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD for brief model."""

    async def get_by_project(
        self,
        db: AsyncSession,
        *,
        project_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """Get briefs by project."""
        query = select(self.model).where(
            self.model.project_id == project_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()


crud_tenants = TenantCRUD(Tenant)
crud_projects = ProjectCRUD(Project)
crud_tracked_pages = TrackedPageCRUD(TrackedPage)
crud_briefs = BriefCRUD(Brief) 