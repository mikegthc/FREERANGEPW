from typing import List, Optional, Dict, Any, Tuple

from fastapi import HTTPException
from fastcrud import FastCRUD
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.app.models.seo import Brief, Keyword, BriefKeyword
from src.app.schemas.keyword import (
    KeywordCreate,
    KeywordUpdate,
    KeywordResponse,
    BriefKeywordCreate,
    BriefKeywordUpdate,
    BriefKeywordResponse,
)


class KeywordCRUD(FastCRUD[Keyword, KeywordCreate, KeywordUpdate, KeywordResponse, dict, dict]):
    """CRUD operations for Keyword model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: KeywordCreate, owner_id: int
    ) -> Keyword:
        """Create a new keyword with owner."""
        # Check for duplicate keyword in the same tenant
        existing = await self.get_by_text_and_tenant(
            db, keyword_text=obj_in.keyword_text, tenant_id=obj_in.tenant_id
        )
        if existing:
            raise HTTPException(
                status_code=400,
                detail="Keyword already exists for this tenant",
            )

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_text_and_tenant(
        self, db: AsyncSession, *, keyword_text: str, tenant_id: Optional[int]
    ) -> Optional[Keyword]:
        """Get keyword by text and tenant ID."""
        query = select(self.model).filter(
            self.model.keyword_text == keyword_text,
            self.model.tenant_id == tenant_id,
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_multi_by_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[Keyword]:
        """Get keywords by tenant ID."""
        query = (
            select(self.model)
            .filter(self.model.tenant_id == tenant_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_with_metrics(
        self, db: AsyncSession, *, keyword_id: int
    ) -> Tuple[Keyword, Dict[str, Any]]:
        """Get keyword with usage metrics."""
        # Get the keyword
        keyword = await self.get(db, id=keyword_id)
        if not keyword:
            raise HTTPException(status_code=404, detail="Keyword not found")

        # Get metrics
        metrics_query = (
            select(
                func.count(BriefKeyword.id).label("total_briefs"),
                func.avg(BriefKeyword.volume).label("avg_volume"),
                func.avg(BriefKeyword.kd).label("avg_difficulty"),
                func.avg(BriefKeyword.score).label("avg_score"),
            )
            .filter(BriefKeyword.keyword_id == keyword_id)
        )
        metrics = await db.execute(metrics_query)
        metrics_row = metrics.one()

        return keyword, {
            "total_briefs": metrics_row.total_briefs,
            "avg_volume": float(metrics_row.avg_volume) if metrics_row.avg_volume else None,
            "avg_difficulty": float(metrics_row.avg_difficulty) if metrics_row.avg_difficulty else None,
            "avg_score": float(metrics_row.avg_score) if metrics_row.avg_score else None,
        }


class BriefKeywordCRUD(FastCRUD[BriefKeyword, BriefKeywordCreate, BriefKeywordUpdate, BriefKeywordResponse, dict, dict]):
    """CRUD operations for BriefKeyword model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: BriefKeywordCreate, owner_id: int
    ) -> BriefKeyword:
        """Create a new brief keyword with owner."""
        # Check if brief exists
        brief = await db.get(Brief, obj_in.brief_id)
        if not brief:
            raise HTTPException(status_code=404, detail="Brief not found")

        # Check if keyword exists
        keyword = await db.get(Keyword, obj_in.keyword_id)
        if not keyword:
            raise HTTPException(status_code=404, detail="Keyword not found")

        # Check for duplicate keyword in the same brief
        existing = await self.get_by_brief_and_keyword(
            db, brief_id=obj_in.brief_id, keyword_id=obj_in.keyword_id
        )
        if existing:
            raise HTTPException(
                status_code=400,
                detail="Keyword already associated with this brief",
            )

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_brief_and_keyword(
        self, db: AsyncSession, *, brief_id: int, keyword_id: int
    ) -> Optional[BriefKeyword]:
        """Get brief keyword by brief ID and keyword ID."""
        query = select(self.model).filter(
            self.model.brief_id == brief_id,
            self.model.keyword_id == keyword_id,
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_brief(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[BriefKeyword]:
        """Get brief keywords by brief ID."""
        query = (
            select(self.model)
            .options(joinedload(self.model.keyword))
            .filter(self.model.brief_id == brief_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.unique().scalars().all()

    async def get_by_keyword(
        self,
        db: AsyncSession,
        *,
        keyword_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[BriefKeyword]:
        """Get brief keywords by keyword ID."""
        query = (
            select(self.model)
            .filter(self.model.keyword_id == keyword_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()


keyword = KeywordCRUD(Keyword)
brief_keyword = BriefKeywordCRUD(BriefKeyword) 