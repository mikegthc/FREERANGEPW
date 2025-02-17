"""CRUD operations for SEO models."""
from typing import Optional, List
from datetime import datetime, UTC

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from sqlalchemy.orm import selectinload

from ..core.db.crud_base import BaseCRUD
from ..models.tenant import Tenant
from ..models.seo import (
    Brief, Project, TrackedPage,
    Keyword, BriefKeyword
)
from ..models.enums import PageType, PageStatus, CountryEnum, LanguageEnum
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

    async def create_with_owner(
        self,
        db: AsyncSession,
        *,
        obj_in: BriefCreate,
        owner_id: int
    ) -> Brief:
        """Create a new brief with owner."""
        # Get project to get tenant_id
        project_query = select(Project).where(Project.id == obj_in.project_id)
        project = (await db.execute(project_query)).scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Extract URL and exclude it from obj_data
        url = obj_in.url
        obj_data = obj_in.model_dump(exclude={'url'})
        
        # Create brief without URL
        db_obj = self.model(**obj_data)
        
        # Set created_at and owner with timezone
        now = datetime.now(UTC)
        db_obj.created_at = now
        db_obj.updated_at = now
        db_obj.created_by_id = owner_id
        
        # Add to session and flush to get ID
        db.add(db_obj)
        await db.flush()
        
        # Set URL if provided
        if url:
            # Create tracked page directly
            from ..models.tracked_page import TrackedPage
            page = TrackedPage(
                main_url=url,
                brief_id=db_obj.id,  # Use ID directly instead of relationship
                language=db_obj.language,
                page_type=PageType.LANDING,
                status=PageStatus.ACTIVE,
                tenant_id=project.tenant_id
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

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: BriefCreate
    ) -> Brief:
        """Create a new brief."""
        # Get project to get tenant_id
        project_query = select(Project).where(Project.id == obj_in.project_id)
        project = (await db.execute(project_query)).scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        # Extract URL and exclude it from obj_data
        url = obj_in.url
        obj_data = obj_in.model_dump(exclude={'url'})
        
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
                tenant_id=project.tenant_id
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

    async def update(
        self,
        db: AsyncSession,
        *,
        db_obj: Brief,
        obj_in: BriefUpdate
    ) -> Brief:
        """Update a brief."""
        update_data = obj_in.model_dump(exclude_unset=True)
        
        # Handle URL update separately
        url = update_data.pop('url', None)
        
        # Update other fields
        for field, value in update_data.items():
            setattr(db_obj, field, value)
            
        # Set updated_at with timezone
        db_obj.updated_at = datetime.now(UTC)
        
        # Update URL if provided
        if url is not None:
            # Get project to get tenant_id if needed
            project_query = select(Project).where(Project.id == db_obj.project_id)
            project = (await db.execute(project_query)).scalar_one_or_none()
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
                
            # Get existing tracked page or create new one
            tracked_pages = await db_obj.awaitable_attrs.tracked_pages
            if not tracked_pages:
                page = TrackedPage(
                    main_url=url,
                    brief_id=db_obj.id,
                    language=db_obj.language,
                    page_type=PageType.LANDING,
                    status=PageStatus.ACTIVE,
                    tenant_id=project.tenant_id
                )
                db.add(page)
            else:
                tracked_pages[0].main_url = url
        
        await db.commit()
        
        # Refresh with eager loading
        stmt = (
            select(self.model)
            .options(selectinload(self.model.tracked_pages))
            .where(self.model.id == db_obj.id)
        )
        result = await db.execute(stmt)
        return result.scalar_one()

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