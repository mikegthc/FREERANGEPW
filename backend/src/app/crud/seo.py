from typing import Optional

from fastapi import HTTPException
from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.seo import Tenant, Project, TrackedPage, Brief, TenantRole
from ..models.tenant_user import tenant_user
from ..schemas.seo import (
    TenantCreateDB, TenantUpdate,
    ProjectCreate, ProjectCreateDB, ProjectUpdate,
    TrackedPageCreate, TrackedPageUpdate,
    BriefCreate, BriefUpdate
)


class TenantCRUD(FastCRUD[Tenant, TenantCreateDB, TenantUpdate, int, str, str]):
    """CRUD operations for Tenant model"""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Optional[Tenant]:
        """Get a tenant by its name"""
        stmt = select(self.model).where(self.model.name == name, self.model.is_deleted.is_(False))
        result = await db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create(self, db: AsyncSession, *, object: TenantCreateDB) -> Tenant:
        """Create a new tenant and add creator as admin"""
        # Create tenant
        db_obj = self.model(**object.model_dump())
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        
        # Add creator as admin
        stmt = tenant_user.insert().values(
            user_id=object.created_by_id,
            tenant_id=db_obj.id,
            role=TenantRole.ADMIN
        )
        await db.execute(stmt)
        await db.commit()
        
        return db_obj


class ProjectCRUD(FastCRUD[Project, ProjectCreateDB, ProjectUpdate, int, str, str]):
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
    
    async def create(self, db: AsyncSession, *, obj_in: TrackedPageCreate, created_by_id: int) -> TrackedPage:
        """Create a new tracked page"""
        obj_in_data = obj_in.model_dump()
        # Convert HttpUrl to string
        obj_in_data["main_url"] = str(obj_in_data["main_url"])
        # Convert Enum values to strings
        obj_in_data["language"] = obj_in_data["language"].value
        obj_in_data["status"] = obj_in_data["status"].value
        
        db_obj = self.model(**obj_in_data, created_by_id=created_by_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj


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
    
    async def create(self, db: AsyncSession, *, obj_in: BriefCreate, created_by_id: int) -> Brief:
        """Create a new brief"""
        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=created_by_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj


# Create CRUD instances
tenant = TenantCRUD(model=Tenant)
project = ProjectCRUD(model=Project)
tracked_page = TrackedPageCRUD(model=TrackedPage)
brief = BriefCRUD(model=Brief) 