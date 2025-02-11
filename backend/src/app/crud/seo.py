from typing import Optional

from fastapi import HTTPException
from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.seo import Tenant, Project, TrackedPage, Brief
from ..schemas.seo import (
    TenantCreate, TenantUpdate,
    ProjectCreate, ProjectUpdate,
    TrackedPageCreate, TrackedPageUpdate,
    BriefCreate, BriefUpdate
)


class TenantCRUD(FastCRUD[Tenant, TenantCreate, TenantUpdate, int, str, str]):
    """CRUD operations for Tenant model"""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Optional[Tenant]:
        """Get a tenant by its name"""
        stmt = select(self.model).where(self.model.name == name, self.model.is_deleted.is_(False))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


class ProjectCRUD(FastCRUD[Project, ProjectCreate, ProjectUpdate, int, str, str]):
    """CRUD operations for Project model"""

    async def get_by_tenant(self, db: AsyncSession, *, tenant_id: int, skip: int = 0, limit: int = 100):
        """Get all projects for a tenant"""
        stmt = (
            select(self.model)
            .where(self.model.tenant_id == tenant_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()


class TrackedPageCRUD(FastCRUD[TrackedPage, TrackedPageCreate, TrackedPageUpdate, int, str, str]):
    """CRUD operations for TrackedPage model"""

    async def get_by_project(self, db: AsyncSession, *, project_id: int, skip: int = 0, limit: int = 100):
        """Get all tracked pages for a project"""
        stmt = (
            select(self.model)
            .where(self.model.project_id == project_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_url(self, db: AsyncSession, *, url: str) -> Optional[TrackedPage]:
        """Get a tracked page by its URL"""
        stmt = select(self.model).where(self.model.main_url == url, self.model.is_deleted.is_(False))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


class BriefCRUD(FastCRUD[Brief, BriefCreate, BriefUpdate, int, str, str]):
    """CRUD operations for Brief model"""

    async def get_by_tracked_page(self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100):
        """Get all briefs for a tracked page"""
        stmt = (
            select(self.model)
            .where(self.model.tracked_page_id == tracked_page_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()


# Create CRUD instances
tenant = TenantCRUD(model=Tenant)
project = ProjectCRUD(model=Project)
tracked_page = TrackedPageCRUD(model=TrackedPage)
brief = BriefCRUD(model=Brief) 