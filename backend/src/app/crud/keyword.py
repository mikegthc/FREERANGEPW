"""CRUD operations for Keyword model."""
from typing import List, Optional, Dict, Any
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from ..core.db.crud_base import BaseCRUD
from ..models.seo import Keyword, BriefKeyword
from ..schemas.keyword import (
    KeywordCreate, KeywordUpdate,
    BriefKeywordCreate, BriefKeywordUpdate
)


class KeywordCRUD(BaseCRUD[Keyword, KeywordCreate, KeywordUpdate]):
    """CRUD for keyword model."""

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: KeywordCreate
    ) -> Keyword:

        db_obj = self.model(**obj_in.model_dump(exclude_unset=True))
        db_obj.is_deleted = False
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj
    

    async def get_by_text(
        self,
        db: AsyncSession,
        *,
        keyword_text: str,
        language: str
    ) -> Optional[Keyword]:
        """Get keyword by text and language."""
        query = select(self.model).where(
            self.model.keyword_text == keyword_text,
            self.model.language == language,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_with_metrics(
        self,
        db: AsyncSession,
        *,
        keyword_id: int
    ) -> tuple[Optional[Keyword], Dict[str, Any]]:
        """Get keyword with usage metrics."""
        # Get keyword
        keyword = await self.get(db=db, id=keyword_id)
        if not keyword:
            return None, {}

        # Get metrics
        metrics = {
            "total_briefs": 0,  # Count of briefs using this keyword
            "avg_volume": None,  # Average search volume
            "avg_difficulty": None,  # Average keyword difficulty
            "avg_score": None,  # Average score
        }

        # Get brief count
        brief_count = await db.scalar(
            select(func.count())
            .where(self.model.id == keyword_id)
        )
        metrics["total_briefs"] = brief_count or 0

        return keyword, metrics


class BriefKeywordCRUD(BaseCRUD[BriefKeyword, BriefKeywordCreate, BriefKeywordUpdate]):
    """CRUD for brief keyword model."""

    async def create(
        self,
        db: AsyncSession,
        *,
        obj_in: BriefKeywordCreate
    ) -> BriefKeyword:
        """Create a new brief keyword."""
        db_obj = self.model(**obj_in.model_dump())
        db_obj.is_deleted = False
        db.add(db_obj)
        await db.commit()
        
        # Refresh with eager loading of the keyword relationship
        stmt = select(self.model).options(
            selectinload(self.model.keyword)
        ).where(self.model.id == db_obj.id)
        result = await db.execute(stmt)
        return result.scalar_one()

    async def get_by_brief(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List[BriefKeyword]:
        """Get keywords for a brief."""
        query = select(self.model).options(
            selectinload(self.model.keyword)
        ).where(
            self.model.brief_id == brief_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_brief_primary_keyword(
        self,
        db: AsyncSession,
        *,
        brief_id: int
    ) -> Optional[BriefKeyword]:
        """Get primary keyword for a brief."""
        query = select(self.model).options(
            selectinload(self.model.keyword)
        ).where(
            self.model.brief_id == brief_id,
            self.model.is_deleted.is_(False),
            self.model.is_primary.is_(True)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()
    
    async def get_by_brief_and_keyword(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        keyword_id: int
    ) -> Optional[BriefKeyword]:
        """Get brief keyword by brief and keyword IDs."""
        query = select(self.model).options(
            selectinload(self.model.keyword)
        ).where(
            self.model.brief_id == brief_id,
            self.model.keyword_id == keyword_id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get(
        self,
        db: AsyncSession,
        id: int
    ) -> Optional[BriefKeyword]:
        """Get brief keyword by ID."""
        query = select(self.model).options(
            selectinload(self.model.keyword)
        ).where(
            self.model.id == id,
            self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_brief_for_frontend(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        skip: int = 0,
        limit: int = 100
    ) -> List:
        """Get keywords for a brief with formatting for frontend."""
        query = (
            select(self.model, Keyword.keyword_text)
            .join(Keyword, self.model.keyword_id == Keyword.id)
            .where(
                self.model.brief_id == brief_id,
            )
            .order_by(BriefKeyword.score.desc().nulls_last())
            .offset(skip).limit(limit)
        )
        result = await db.execute(query)
        keywords = result.all()
        primary_keyword = await self.get_brief_primary_keyword(db, brief_id=brief_id)
        data = [
            {
                "keyword": kw_text,
                "volume": brief_kw.volume,
                "id": brief_kw.id,
                "kd": brief_kw.kd,
                "intents": await numerical_intent_to_letters(brief_kw.intent),
                "values": await usage_to_single_vector(brief_kw),
                "gap": await has_gap(brief_kw),
                "suggested": brief_kw.suggested,
                "ai_suggested": brief_kw.ai_suggested,
                "score": brief_kw.score,
                "cosine_similarity": brief_kw.cosine_similarity,
                "intent_score": await get_intent_score(brief_kw, getattr(primary_keyword, "intent", None))
            }
            for brief_kw, kw_text in keywords
        ]
        return data
    
    async def get_by_brief_and_id_for_frontend(
        self,
        db: AsyncSession,
        *,
        brief_id: int,
        brief_keyword_ids: List[int]
    ) -> List[BriefKeyword]:
        query = (
            select(self.model, Keyword.keyword_text)
            .join(Keyword, self.model.keyword_id == Keyword.id)
            .where(
                self.model.brief_id == brief_id,
                self.model.id.in_(brief_keyword_ids),
                self.model.is_deleted.is_(False)
            )
        )
        result = await db.execute(query)
        keywords = result.all()
        primary_keyword = await self.get_brief_primary_keyword(db, brief_id=brief_id)
        data = [
            {
                "keyword": kw_text,
                "volume": brief_kw.volume,
                "id": brief_kw.id,
                "kd": brief_kw.kd,
                "intents": await numerical_intent_to_letters(brief_kw.intent),
                "values": await usage_to_single_vector(brief_kw),
                "gap": await has_gap(brief_kw),
                "suggested": brief_kw.suggested,
                "ai_suggested": brief_kw.ai_suggested,
                "score": brief_kw.score,
                "cosine_similarity": brief_kw.cosine_similarity,
                "intent_score": await get_intent_score(brief_kw, primary_keyword.intent)
            }
            for brief_kw, kw_text in keywords
        ]
        return data
    
async def numerical_intent_to_letters(intent: str|list):
    numerical_to_letter_mapping = {
        "0": "I",
        "1": "N",
        "2": "C",
        "3": "T"
    }
    if not intent:
        return []
    return [numerical_to_letter_mapping.get(i, "I") for i in intent]
    
async def usage_to_single_vector(brief_keyword: BriefKeyword) -> List[int]:
    if brief_keyword.competitor_usage:
        try: 
            return brief_keyword.competitor_usage["competitor_usage"] + [brief_keyword.competitor_usage["domestic_usage"]]
        except:
            return []
    else:
        return []

async def has_gap(brief_keyword: BriefKeyword) -> bool:
    if not brief_keyword.competitor_usage:
        return False
    if not brief_keyword.competitor_usage["domestic_usage"] and any(brief_keyword.competitor_usage["competitor_usage"]):
        return True
    return False

async def get_intent_score(brief_keyword: BriefKeyword, primary_intents: str|list) -> int:
    if not brief_keyword.intent:
        return 0
    if not primary_intents:
        return 0

    for intent in brief_keyword.intent:
        if intent in primary_intents:
            return 1
    return 0

keyword_crud = KeywordCRUD(Keyword)
brief_keyword = BriefKeywordCRUD(BriefKeyword) 