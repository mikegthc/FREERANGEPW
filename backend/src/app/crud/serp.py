from typing import List, Optional, Dict, Any

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, Session

from app.models.project import Project
from app.models.serp import SerpQuery, SerpEntry
from app.schemas.serp import (
    SerpQueryCreate,
    SerpQueryUpdate,
    SerpEntryCreate,
    SerpEntryUpdate,
)
from src.app.core.db.crud_base import BaseCRUD


class SerpQueryCRUD(BaseCRUD[SerpQuery, SerpQueryCreate, SerpQueryUpdate]):
    """CRUD operations for SerpQuery model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: SerpQueryCreate, owner_id: int
    ) -> SerpQuery:
        """Create a new SERP query with owner."""
        # Check if project exists
        project = await db.get(Project, obj_in.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_project(
        self,
        db: AsyncSession,
        *,
        project_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[SerpQuery]:
        """Get SERP queries by project ID."""
        query = (
            select(self.model)
            .options(joinedload(self.model.entries))
            .filter(self.model.project_id == project_id)
            .order_by(self.model.scraped_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def get_by_query_text(
        self,
        db: AsyncSession,
        *,
        query_text: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[SerpQuery]:
        """Get SERP queries by query text."""
        query = (
            select(self.model)
            .options(joinedload(self.model.entries))
            .filter(self.model.query == query_text)
            .order_by(self.model.scraped_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def get_historical_data(
        self,
        db: AsyncSession,
        *,
        query_text: str,
        timeframe: str = "1m"  # 1d, 1w, 1m, 3m, 6m, 1y
    ) -> Dict[str, Any]:
        """Get historical SERP data for a query."""
        # Implement timeframe filtering logic
        queries = await self.get_by_query_text(db, query_text=query_text)
        
        # Process historical data
        data_points = []
        trends = {}
        competitor_analysis = {}
        
        # Implement data processing logic
        
        return {
            "query": query_text,
            "timeframe": timeframe,
            "data_points": data_points,
            "trends": trends,
            "competitor_analysis": competitor_analysis,
        }

    def get_by_brief(self, db: Session, brief_id: int) -> List[SerpQuery]:
        return db.query(self.model).filter(self.model.brief_id == brief_id).all()

    async def get_by_keyword(
        self,
        db: AsyncSession,
        *,
        keyword_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[SerpQuery]:
        """Get SERP queries by keyword ID."""
        query = (
            select(self.model)
            .filter(self.model.keyword_id == keyword_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_latest_by_keyword(
        self,
        db: AsyncSession,
        *,
        keyword_id: int
    ) -> Optional[SerpQuery]:
        """Get latest SERP query by keyword ID."""
        query = (
            select(self.model)
            .filter(self.model.keyword_id == keyword_id)
            .order_by(self.model.created_at.desc())
            .limit(1)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()


class SerpEntryCRUD(BaseCRUD[SerpEntry, SerpEntryCreate, SerpEntryUpdate]):
    """CRUD operations for SerpEntry model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: SerpEntryCreate, owner_id: int
    ) -> SerpEntry:
        """Create a new SERP entry with owner."""
        # Check if query exists
        query = await db.get(SerpQuery, obj_in.serp_query_id)
        if not query:
            raise HTTPException(status_code=404, detail="SERP query not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_query(
        self,
        db: AsyncSession,
        *,
        query_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[SerpEntry]:
        """Get SERP entries by query ID."""
        query = (
            select(self.model)
            .filter(self.model.query_id == query_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_domain(
        self,
        db: AsyncSession,
        *,
        domain: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[SerpEntry]:
        """Get SERP entries by domain."""
        query = (
            select(self.model)
            .filter(self.model.domain == domain)
            .order_by(self.model.rank)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_competitor_analysis(
        self, db: AsyncSession, *, domain: str
    ) -> Dict[str, Any]:
        """Get competitor analysis for a domain."""
        # Get all entries for the domain
        entries = await self.get_by_domain(db, domain=domain)
        
        # Calculate metrics
        total_rankings = len(entries)
        average_position = (
            sum(entry.rank for entry in entries) / total_rankings
            if total_rankings > 0
            else 0
        )
        
        # Calculate ranking distribution
        ranking_distribution = {
            "1-3": sum(1 for e in entries if 1 <= e.rank <= 3),
            "4-10": sum(1 for e in entries if 4 <= e.rank <= 10),
            "11-20": sum(1 for e in entries if 11 <= e.rank <= 20),
            "21+": sum(1 for e in entries if e.rank > 20),
        }
        
        # Get trending keywords (implement logic)
        trending_keywords = []
        
        return {
            "domain": domain,
            "total_rankings": total_rankings,
            "average_position": average_position,
            "visibility_score": self._calculate_visibility_score(entries),
            "ranking_distribution": ranking_distribution,
            "trending_keywords": trending_keywords,
        }

    def _calculate_visibility_score(self, entries: List[SerpEntry]) -> float:
        """Calculate visibility score based on rankings."""
        if not entries:
            return 0.0
            
        # Implement visibility score calculation logic
        # Example: weighted average of rankings
        weights = {
            1: 1.0,  # Position 1 gets full weight
            2: 0.9,  # Position 2 gets 90% weight
            3: 0.8,  # etc.
            4: 0.7,
            5: 0.6,
            6: 0.5,
            7: 0.4,
            8: 0.3,
            9: 0.2,
            10: 0.1,
        }
        
        score = 0.0
        for entry in entries:
            if entry.rank <= 10:
                score += weights.get(entry.rank, 0)
                
        return score / len(entries)


serp_query = SerpQueryCRUD(SerpQuery)
serp_entry = SerpEntryCRUD(SerpEntry) 