from typing import List, Optional, Dict, Any
from datetime import datetime, UTC
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from ..core.db.crud_base import BaseCRUD
from ..models.seo import Brief, BriefSection, SectionTemplate
from ..models.serp import BriefCompetitor, CompetitorPage
from ..schemas.brief import (
    BriefCreate,
    BriefUpdate,
    BriefSectionCreate,
    BriefSectionUpdate,
)
from ..schemas.competitor import BriefCompetitorCreate, BriefCompetitorUpdate
from ..models.tenant import Tenant
from ..models.tracked_page import TrackedPage, PageType, PageStatus


class BriefCRUD(BaseCRUD[Brief, BriefCreate, BriefUpdate]):
    """CRUD for brief model."""

    REQUIRED_SECTIONS = [
        "overview",
        "keyword_analysis",
        "competitor_analysis",
        "seo_structure", 
        "performance", 
        "content_analysis"
    ]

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

        # Get templates for brief's language
        template_query = select(SectionTemplate).where(
            SectionTemplate.language == db_obj.language,
            SectionTemplate.is_deleted == False
        ).order_by(SectionTemplate.section_type)
        templates = (await db.execute(template_query)).scalars().all()
        
        # Create a map of section_type -> template for easier lookup
        template_map = {t.section_type: t for t in templates}

        # Create required sections
        for section_name in self.REQUIRED_SECTIONS:
            template = template_map.get(section_name)
            if template:
                # Process template content to replace placeholders with brief data
                content = template.default_text
                if "{{focus_keyword}}" in content:
                    content = content.replace("{{focus_keyword}}", db_obj.focus_keyword or "")
                if "{{page_url}}" in content:
                    content = content.replace("{{page_url}}", url or "")
                if "{{page_type}}" in content:
                    content = content.replace("{{page_type}}", db_obj.page_type.value if db_obj.page_type else "")
                if "{{country}}" in content:
                    content = content.replace("{{country}}", db_obj.country.value if db_obj.country else "")
                if "{{language}}" in content:
                    content = content.replace("{{language}}", db_obj.language.value if db_obj.language else "")
                if "{{current_rank}}" in content:
                    content = content.replace("{{current_rank}}", str(db_obj.current_rank or "N/A"))
                
                section = BriefSection(
                    brief_id=db_obj.id,
                    name=section_name,
                    content=content,
                    display=True,
                    template_id=template.id,
                    created_at=now,
                    updated_at=now,
                    created_by_id=db_obj.created_by_id
                )
            else:
                # Fallback content if no template is found
                section = BriefSection(
                    brief_id=db_obj.id,
                    name=section_name,
                    content=f"# {section_name.title()}\nContent will be available after processing.",
                    display=True,
                    template_id=None,
                    created_at=now,
                    updated_at=now,
                    created_by_id=db_obj.created_by_id
                )
            
            db.add(section)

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
            .options(
                selectinload(self.model.tracked_pages),
                selectinload(self.model.sections)
            )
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


class BriefCompetitorCRUD(BaseCRUD[BriefCompetitor, BriefCompetitorCreate, BriefCompetitorUpdate]):
    """CRUD operations for managing brief competitors."""
    
    def __init__(self):
        super().__init__(BriefCompetitor)
    
    async def get_by_brief(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[BriefCompetitor]:
        """Get all competitors for a brief."""
        query = (
            select(self.model)
            .where(self.model.brief_id == brief_id)
            .options(joinedload(self.model.competitor_page))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()
    
    async def get_primary_competitors(
        self,
        db: AsyncSession,
        *,
        brief_id: int
    ) -> List[BriefCompetitor]:
        """Get primary competitors for a brief."""
        query = (
            select(self.model)
            .where(
                and_(
                    self.model.brief_id == brief_id,
                    self.model.is_primary == True
                )
            )
            .options(joinedload(self.model.competitor_page))
        )
        result = await db.execute(query)
        return result.scalars().all()
    
    async def update_competitor_rank(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        competitor_page_id: int,
        rank: int
    ) -> Optional[BriefCompetitor]:
        """Update the rank of a competitor for a brief."""
        query = (
            select(self.model)
            .where(
                and_(
                    self.model.brief_id == brief_id,
                    self.model.competitor_page_id == competitor_page_id
                )
            )
        )
        result = await db.execute(query)
        competitor = result.scalar_one_or_none()
        
        if competitor:
            competitor.latest_rank = rank
            competitor.latest_serp_check = datetime.now(UTC)
            competitor.last_seen = datetime.now(UTC)
            competitor.competitor_metadata = {
                **(competitor.competitor_metadata or {}),
                "rank_history": [
                    *((competitor.competitor_metadata or {}).get("rank_history", [])),
                    {"rank": rank, "date": datetime.now(UTC).isoformat()}
                ]
            }
            await db.commit()
            
        return competitor
    
    async def add_or_update_competitor(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        competitor_page_id: int,
        is_primary: bool = False,
        source: str = "manual"
    ) -> BriefCompetitor:
        """Add or update a competitor for a brief."""
        query = (
            select(self.model)
            .where(
                and_(
                    self.model.brief_id == brief_id,
                    self.model.competitor_page_id == competitor_page_id
                )
            )
        )
        result = await db.execute(query)
        competitor = result.scalar_one_or_none()
        
        if competitor:
            competitor.is_primary = is_primary
            competitor.last_seen = datetime.now(UTC)
            competitor.competitor_metadata = {
                **(competitor.competitor_metadata or {}),
                "last_updated": datetime.now(UTC).isoformat(),
                "source": source
            }
        else:
            competitor = BriefCompetitor(
                brief_id=brief_id,
                competitor_page_id=competitor_page_id,
                is_primary=is_primary,
                source=source
            )
            db.add(competitor)
        
        await db.commit()
        await db.refresh(competitor)
        return competitor
    
    async def remove_competitor(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        competitor_page_id: int
    ) -> bool:
        """Remove a competitor from a brief."""
        query = (
            select(self.model)
            .where(
                and_(
                    self.model.brief_id == brief_id,
                    self.model.competitor_page_id == competitor_page_id
                )
            )
        )
        result = await db.execute(query)
        competitor = result.scalar_one_or_none()
        
        if competitor:
            await db.delete(competitor)
            await db.commit()
            return True
        return False


crud_briefs = BriefCRUD(Brief)
crud_brief_sections = BriefSectionCRUD(BriefSection)
crud_brief_competitors = BriefCompetitorCRUD() 