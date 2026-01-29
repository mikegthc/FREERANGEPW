"""CRUD operations for Keyword model."""

import asyncio
from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.db.crud_base import BaseCRUD
from src.app.core.worker.tasks.keyword_extraction_tasks import KeywordScoringResult
from src.app.models.enums import OpportunityLabel, RankabilityLabel, StrategicFitLabel
from src.app.models.seo import BriefKeyword, Keyword
from src.app.schemas.keyword import (
    BriefKeywordCreate,
    BriefKeywordUpdate,
    KeywordCreate,
    KeywordUpdate,
)


class KeywordCRUD(BaseCRUD[Keyword, KeywordCreate, KeywordUpdate]):
    """CRUD for keyword model."""

    async def create(self, db: AsyncSession, *, obj_in: KeywordCreate) -> Keyword:
        db_obj = self.model(**obj_in.model_dump(exclude_unset=True))
        db_obj.is_deleted = False
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_text(self, db: AsyncSession, *, keyword_text: str, language: str) -> Keyword | None:
        """Get keyword by text and language."""
        query = select(self.model).where(
            self.model.keyword_text == keyword_text, self.model.language == language, self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_with_metrics(self, db: AsyncSession, *, keyword_id: int) -> tuple[Keyword | None, dict[str, Any]]:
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
            .select_from(BriefKeyword)
            .where(BriefKeyword.keyword_id == keyword_id)
        )
        metrics["total_briefs"] = brief_count or 0

        return keyword, metrics


class BriefKeywordCRUD(BaseCRUD[BriefKeyword, BriefKeywordCreate, BriefKeywordUpdate]):
    """CRUD for brief keyword model."""

    async def create(self, db: AsyncSession, *, obj_in: BriefKeywordCreate) -> BriefKeyword:
        """Create a new brief keyword."""
        db_obj = self.model(**obj_in.model_dump())
        db_obj.is_deleted = False
        db.add(db_obj)
        await db.commit()

        # Refresh with eager loading of the keyword relationship
        stmt = select(self.model).options(selectinload(self.model.keyword)).where(self.model.id == db_obj.id)
        result = await db.execute(stmt)
        return result.scalar_one()

    async def get_by_brief(
        self, db: AsyncSession, *, document_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[BriefKeyword]:
        """Get keywords for a brief."""
        query = (
            select(self.model)
            .options(selectinload(self.model.keyword))
            .where(self.model.document_id == document_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_statuses(
        self, db: AsyncSession, *, brief_keyword_ids: Sequence[int]
    ) -> dict[int, str]:
        """Get statuses of brief keywords for a brief."""
        query = select(self.model.id, self.model.status).where(
            self.model.id.in_(brief_keyword_ids), self.model.is_deleted.is_(False)
        )
        result = await db.execute(query)
        return {row[0]: row[1] for row in result.all()}

    async def get_brief_primary_keyword(self, db: AsyncSession, *, document_id: int) -> BriefKeyword | None:
        """Get primary keyword for a brief."""
        query = (
            select(self.model)
            .options(selectinload(self.model.keyword))
            .where(self.model.document_id == document_id, self.model.is_deleted.is_(False), self.model.is_primary.is_(True))
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_brief_suggested_keywords(
        self, db: AsyncSession, *, document_id: int
    ) -> Sequence[BriefKeyword]:
        """Get suggested keywords for a brief."""
        query = (
            select(self.model)
            .options(selectinload(self.model.keyword))
            .where(
                self.model.document_id == document_id,
                self.model.is_deleted.is_(False),
                self.model.suggested.is_(True),
            )
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_brief_and_keyword(
        self, db: AsyncSession, *, document_id: int, keyword_id: int
    ) -> BriefKeyword | None:
        """Get brief keyword by document and keyword IDs."""
        query = (
            select(self.model)
            .options(selectinload(self.model.keyword))
            .where(
                self.model.document_id == document_id, self.model.keyword_id == keyword_id, self.model.is_deleted.is_(False)
            )
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get(self, db: AsyncSession, id: int, *, include_deleted: bool = False) -> BriefKeyword | None:
        """Get brief keyword by ID."""
        query = (
            select(self.model)
            .options(selectinload(self.model.keyword))
            .where(self.model.id == id, self.model.is_deleted.is_(False))
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def format_keywords_for_frontend(
        self,
        db: "AsyncSession",
        *,
        document_id: int,
        domestic_available: bool = True,
        rows: Sequence[tuple[BriefKeyword, str]],
        overrides: Mapping[int, KeywordScoringResult] | None = None,
    ) -> list[dict[str, Any]]:
        """Turn (BriefKeyword, keyword_text) rows into the frontend shape."""
        primary_keyword = await self.get_brief_primary_keyword(db, document_id=document_id)
        primary_intent = getattr(primary_keyword, "intent", None)

        async def _format_one(brief_kw: BriefKeyword, kw_text: str) -> dict[str, Any]:
            override = overrides.get(brief_kw.id) if overrides else None

            # use override if present, otherwise DB values
            score = override.score if override is not None else brief_kw.score
            rankability_score = (
                override.rankability_score
                if override is not None
                else brief_kw.rankability_score
            )
            opportunity_score = (
                override.opportunity_score
                if override is not None
                else brief_kw.opportunity_score
            )
            strategic_fit_score = (
                override.strategic_fit_score
                if override is not None
                else brief_kw.strategic_fit_score
            )
            return {
                "keyword": kw_text,
                "volume": brief_kw.volume,
                "id": brief_kw.id,
                "kd": brief_kw.kd,
                "intents": await numerical_intent_to_letters(brief_kw.intent),
                "values": await usage_to_single_vector(
                    brief_kw, domestic_available=domestic_available
                ),
                "gap": await has_gap(brief_kw),
                "suggested": brief_kw.suggested,
                "ai_suggested": brief_kw.ai_suggested,
                "score": score,
                "rankability_score": rankability_score,
                "opportunity_score": opportunity_score,
                "strategic_fit_score": strategic_fit_score,
                "rankability_label": (RankabilityLabel.classify(rankability_score)),
                "opportunity_label": (OpportunityLabel.classify(opportunity_score)),
                "strategic_fit_label": (
                    StrategicFitLabel.classify(strategic_fit_score)
                ),
                "cosine_similarity": brief_kw.cosine_similarity,
                "intent_score": await get_intent_score(brief_kw, primary_intent),
                "status": brief_kw.status,
                "source": brief_kw.source,
            }

        tasks = [_format_one(brief_kw, kw_text) for brief_kw, kw_text in rows]
        return await asyncio.gather(*tasks)

    async def get_by_brief_for_frontend(
        self,
        db: AsyncSession,
        *,
        document_id: int,
        domestic_available: bool = True,
        skip: int = 0,
        limit: int | None = 100,
    ) -> list[dict[str, Any]]:
        """Get keywords for a brief with formatting for frontend."""
        query = (
            select(self.model, Keyword.keyword_text)
            .join(Keyword, self.model.keyword_id == Keyword.id)
            .where(
                self.model.document_id == document_id,
            )
            .order_by(BriefKeyword.score.desc().nulls_last())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        rows = result.tuples().all()
        return await self.format_keywords_for_frontend(
            db,
            document_id=document_id,
            rows=rows,
            domestic_available=domestic_available,
        )

    async def get_by_brief_and_id_for_frontend(
        self,
        db: AsyncSession,
        *,
        document_id: int,
        brief_keyword_ids: Sequence[int],
        domestic_available: bool = True,
    ) -> list[dict[str, Any]]:
        query = (
            select(self.model, Keyword.keyword_text)
            .join(Keyword, self.model.keyword_id == Keyword.id)
            .where(
                self.model.document_id == document_id,
                self.model.id.in_(brief_keyword_ids),
                self.model.is_deleted.is_(False),
            )
        )
        result = await db.execute(query.execution_options(populate_existing=True))
        rows = result.tuples().all()
        return await self.format_keywords_for_frontend(
            db,
            document_id=document_id,
            rows=rows,
            domestic_available=domestic_available,
        )


async def numerical_intent_to_letters(intent: str | Sequence[str] | None) -> list[str]:
    numerical_to_letter_mapping = {"0": "I", "1": "N", "2": "C", "3": "T"}
    if not intent:
        return []
    return [numerical_to_letter_mapping.get(i, "I") for i in intent]


async def usage_to_single_vector(
    brief_keyword: BriefKeyword, domestic_available: bool = True
) -> list[int]:
    if brief_keyword.competitor_usage:
        try:
            competitor_usage: list[int] = brief_keyword.competitor_usage[
                "competitor_usage"
            ]
            if not domestic_available:
                return competitor_usage
            domestic_usage: int = brief_keyword.competitor_usage["domestic_usage"]
            return competitor_usage + [domestic_usage]
        # TODO: handle this better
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


async def get_intent_score(
    brief_keyword: BriefKeyword, primary_intents: str | Sequence[str] | None
) -> int:
    if not brief_keyword.intent:
        return 0
    if not primary_intents:
        return 0

    for intent in brief_keyword.intent:
        if intent in primary_intents:
            return 1
    return 0


crud_keyword = KeywordCRUD(Keyword)
crud_brief_keyword = BriefKeywordCRUD(BriefKeyword)
