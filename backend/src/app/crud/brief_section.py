"""CRUD operations for BriefSection model."""
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.seo import BriefSection
from ..schemas.brief import BriefSectionCreate, BriefSectionUpdate


class CRUDBriefSection(BaseCRUD[BriefSection, BriefSectionCreate, BriefSectionUpdate]):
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


crud_brief_section = CRUDBriefSection(BriefSection)
