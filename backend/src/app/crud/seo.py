from typing import Optional, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import AuditableCRUD
from ..models.seo import Tenant, Project, TrackedPage, Brief, TenantRole
from ..models.tenant_user import tenant_user
from ..schemas.seo import (
    TenantCreateDB, TenantUpdate,
    ProjectCreate, ProjectUpdate,
    TrackedPageCreate, TrackedPageUpdate,
    BriefCreate, BriefUpdate
)


class TenantCRUD(AuditableCRUD[Tenant, TenantCreateDB, TenantUpdate]):
    """CRUD operations for Tenant model with audit trail."""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Optional[Tenant]:
        """Get a tenant by its name"""
        stmt = select(self.model).where(
            self.model.name == name,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create(self, db: AsyncSession, *, obj_in: TenantCreateDB, user_id: int) -> Tenant:
        """Create a new tenant and add creator as admin"""
        # Create tenant using parent method
        db_obj = await super().create(db=db, obj_in=obj_in, user_id=user_id)
        
        # Add creator as admin
        stmt = tenant_user.insert().values(
            user_id=user_id,
            tenant_id=db_obj.id,
            role=TenantRole.ADMIN
        )
        await db.execute(stmt)
        await db.commit()
        
        return db_obj


class ProjectCRUD(AuditableCRUD[Project, ProjectCreate, ProjectUpdate]):
    """CRUD operations for Project model with audit trail."""

    async def get_by_tenant(self, db: AsyncSession, *, tenant_id: int, skip: int = 0, limit: int = 100) -> List[Project]:
        """Get all projects for a tenant"""
        stmt = (
            select(self.model)
            .where(
                self.model.tenant_id == tenant_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()


class TrackedPageCRUD(AuditableCRUD[TrackedPage, TrackedPageCreate, TrackedPageUpdate]):
    """CRUD operations for TrackedPage model with audit trail."""

    async def get_by_project(self, db: AsyncSession, *, project_id: int, skip: int = 0, limit: int = 100) -> List[TrackedPage]:
        """Get all tracked pages for a project"""
        stmt = (
            select(self.model)
            .where(
                self.model.project_id == project_id,
                self.model.is_deleted.is_(False)
            )
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_url(self, db: AsyncSession, *, url: str) -> Optional[TrackedPage]:
        """Get a tracked page by its URL"""
        stmt = select(self.model).where(
            self.model.main_url == url,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create(self, db: AsyncSession, *, obj_in: TrackedPageCreate | dict, user_id: int) -> TrackedPage:
        """Create a new tracked page"""
        if isinstance(obj_in, dict):
            obj_in_data = obj_in
        else:
            obj_in_data = obj_in.model_dump()
            
        # Convert HttpUrl to string
        if "main_url" in obj_in_data:
            obj_in_data["main_url"] = str(obj_in_data["main_url"])
            
        # Convert Enum values to strings if they are enums
        if "language" in obj_in_data and hasattr(obj_in_data["language"], "value"):
            obj_in_data["language"] = obj_in_data["language"].value
        if "status" in obj_in_data and hasattr(obj_in_data["status"], "value"):
            obj_in_data["status"] = obj_in_data["status"].value
        if "page_type" in obj_in_data and hasattr(obj_in_data["page_type"], "value"):
            obj_in_data["page_type"] = obj_in_data["page_type"].value
        
        # Set created_by_id and updated_by_id
        obj_in_data["created_by_id"] = user_id
        obj_in_data["updated_by_id"] = user_id
        
        # Create using parent method
        return await super().create(db=db, obj_in=obj_in_data, user_id=user_id)


class BriefCRUD(AuditableCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD operations for Brief model with audit trail."""

    async def get_by_tracked_page(self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100) -> List[Brief]:
        """Get all briefs for a tracked page"""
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


# Create CRUD instances
tenant = TenantCRUD(model=Tenant)
project = ProjectCRUD(model=Project)
tracked_page = TrackedPageCRUD(model=TrackedPage)
brief = BriefCRUD(model=Brief) 