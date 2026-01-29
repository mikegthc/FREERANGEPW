from collections.abc import Sequence
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.seo import Brief, BriefKeyword, Document
from src.app.models.serp import SerpEntry, SerpQuery
from src.app.schemas.serp import (
    SerpEntryCreate,
    SerpEntryUpdate,
    SerpQueryCreate,
    SerpQueryUpdate,
)


class SerpQueryCRUD(BaseCRUD[SerpQuery, SerpQueryCreate, SerpQueryUpdate]):
    """CRUD operations for SerpQuery model."""

    # TODO: consider removing or refactoring - not used anywhere
    async def create_with_owner(self, db: AsyncSession, *, obj_in: SerpQueryCreate, owner_id: int) -> SerpQuery:
        """Create a new SERP query with owner."""
        # Check if project exists
        project = await db.get(Brief, obj_in.brief_id)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_document(
        self, db: AsyncSession, *, document_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[SerpQuery]:
        """Get SERP queries by document ID."""
        query = (
            select(self.model)
            .options(joinedload(self.model.serp_entries))
            .filter(self.model.document_id == document_id)
            .order_by(self.model.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def get_latest_entries_by_document(
        self, db: AsyncSession, *, document_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[SerpEntry]:
        """Get SERP entries for the latest SERP query by document ID."""
        subquery = (
            select(self.model.id)
            .filter(self.model.document_id == document_id)
            .order_by(self.model.created_at.desc())
            .limit(1)
            .subquery()
        )

        query = (
            select(SerpEntry)
            .filter(SerpEntry.serp_query_id == subquery.c.id)
            .order_by(SerpEntry.rank)
            .offset(skip)
            .limit(limit)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_query_text(
        self, db: AsyncSession, *, query_text: str, skip: int = 0, limit: int = 100
    ) -> Sequence[SerpQuery]:
        """Get SERP queries by query text."""
        query = (
            select(self.model)
            .options(joinedload(self.model.serp_entries))
            .filter(self.model.query == query_text)
            .order_by(self.model.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def get_historical_data(
        self,
        db: AsyncSession,
        *,
        query_text: str,
        timeframe: str = "1m",  # 1d, 1w, 1m, 3m, 6m, 1y
    ) -> dict[str, Any]:
        """Get historical SERP data for a query."""
        # Implement timeframe filtering logic
        queries = await self.get_by_query_text(db, query_text=query_text)

        # Process historical data
        data_points: list = []
        trends: dict = {}
        competitor_analysis: dict = {}

        # Implement data processing logic

        return {
            "query": query_text,
            "timeframe": timeframe,
            "data_points": data_points,
            "trends": trends,
            "competitor_analysis": competitor_analysis,
        }

    # TODO: consider removing or refactoring - not used anywhere
    async def get_by_keyword(
        self,
        db: AsyncSession,
        *,
        keyword_id: int,
        skip: int = 0,
        limit: int = 100,
    ) -> Sequence[SerpQuery]:
        """Get SERP queries for briefs whose PRIMARY brief keyword matches keyword_id."""
        query = (
            select(self.model)
            .join(Document, Document.id == self.model.document_id)
            .join(BriefKeyword, BriefKeyword.document_id == Document.id)
            .options(joinedload(self.model.serp_entries))
            .where(
                BriefKeyword.is_primary.is_(True),  # only primary keyword
                BriefKeyword.keyword_id == keyword_id,  # match the keyword
            )
            .order_by(self.model.created_at.desc())
            .offset(skip)
            .limit(limit)
        )

        result = await db.execute(query)
        # unique() de-duplicates SerpQuery rows if multiple joins would expand them
        return result.unique().scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def get_latest_by_keyword(
        self,
        db: AsyncSession,
        *,
        keyword_id: int,
    ) -> SerpQuery | None:
        """Get the latest SERP query for briefs whose PRIMARY brief keyword matches keyword_id."""
        query = (
            select(self.model)
            .join(Document, Document.id == self.model.document_id)
            .join(BriefKeyword, BriefKeyword.document_id == Document.id)
            .where(
                BriefKeyword.is_primary.is_(True),
                BriefKeyword.keyword_id == keyword_id,
            )
            .order_by(self.model.created_at.desc())
            .limit(1)
        )

        result = await db.execute(query)
        return result.scalar_one_or_none()


class SerpEntryCRUD(BaseCRUD[SerpEntry, SerpEntryCreate, SerpEntryUpdate]):
    """CRUD operations for SerpEntry model."""

    async def get_multi_by_ids(
        self, db: AsyncSession, *, ids: list[int]
    ) -> Sequence[SerpEntry]:
        """Get multiple SERP entries by their IDs."""
        query = select(self.model).filter(self.model.id.in_(ids))
        result = await db.execute(query)
        return result.scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def create_with_owner(self, db: AsyncSession, *, obj_in: SerpEntryCreate, owner_id: int) -> SerpEntry:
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

    # TODO: consider removing or refactoring - not used anywhere
    async def get_by_query(
        self, db: AsyncSession, *, query_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[SerpEntry]:
        """Get SERP entries by query ID."""
        query = (
            select(self.model)
            .filter(self.model.serp_query_id == query_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_domain(
        self, db: AsyncSession, *, domain: str, skip: int = 0, limit: int = 100
    ) -> Sequence[SerpEntry]:
        """Get SERP entries by domain."""
        query = (
            select(self.model).filter(self.model.domain == domain).order_by(self.model.rank).offset(skip).limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def get_competitor_analysis(self, db: AsyncSession, *, domain: str) -> dict[str, Any]:
        """Get competitor analysis for a domain."""
        # Get all entries for the domain
        entries = await self.get_by_domain(db, domain=domain)

        # Calculate metrics
        total_rankings = len(entries)
        average_position = sum(entry.rank for entry in entries) / total_rankings if total_rankings > 0 else 0

        # Calculate ranking distribution
        ranking_distribution = {
            "1-3": sum(1 for e in entries if 1 <= e.rank <= 3),
            "4-10": sum(1 for e in entries if 4 <= e.rank <= 10),
            "11-20": sum(1 for e in entries if 11 <= e.rank <= 20),
            "21+": sum(1 for e in entries if e.rank > 20),
        }

        # Get trending keywords (implement logic)
        trending_keywords: list = []

        return {
            "domain": domain,
            "total_rankings": total_rankings,
            "average_position": average_position,
            "visibility_score": self._calculate_visibility_score(entries),
            "ranking_distribution": ranking_distribution,
            "trending_keywords": trending_keywords,
        }

    def _calculate_visibility_score(self, entries: Sequence[SerpEntry]) -> float:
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


crud_serp_queries = SerpQueryCRUD(SerpQuery)
crud_serp_entries = SerpEntryCRUD(SerpEntry)
