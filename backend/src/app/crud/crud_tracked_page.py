"""CRUD operations for TrackedPage model."""
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.seo import TrackedPage
from ..schemas.tracked_page import TrackedPageCreate, TrackedPageUpdate


class TrackedPageCRUD(BaseCRUD[TrackedPage, TrackedPageCreate, TrackedPageUpdate]):
    """CRUD operations for TrackedPage model."""
    
    async def get_by_url(self, db: AsyncSession, *, url: str) -> Optional[TrackedPage]:
        """
        Get a tracked page by its URL.
        
        Args:
            db: Database session
            url: URL to search for
            
        Returns:
            TrackedPage if found, None otherwise
        """
        query = select(self.model).where(
            self.model.main_url == str(url),
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()
    
    async def get_by_brief(self, db: AsyncSession, *, brief_id: int) -> Optional[TrackedPage]:
        """
        Get a tracked page by its associated brief ID.
        
        Args:
            db: Database session
            brief_id: Brief ID to search for
            
        Returns:
            TrackedPage if found, None otherwise
        """
        query = select(self.model).where(
            self.model.brief_id == brief_id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()


# Create CRUD instance
tracked_page = TrackedPageCRUD(TrackedPage) 