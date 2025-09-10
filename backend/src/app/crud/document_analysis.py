"""CRUD operations for standalone analysis documents.

Provides CRUD classes for `CompetitorAnalysis` and `KeywordAnalysis` that
extend the shared `BaseCRUD` and add convenience helpers for setting
`created_by_id`/`updated_by_id` and performing soft deletes.
"""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.seo import CompetitorAnalysis, KeywordAnalysis
from ..schemas.competitor_analysis import CompetitorAnalysisCreate, CompetitorAnalysisUpdate
from ..schemas.keyword_analysis import KeywordAnalysisCreate, KeywordAnalysisUpdate


class CompetitorAnalysisCRUD(
    BaseCRUD[CompetitorAnalysis, CompetitorAnalysisCreate, CompetitorAnalysisUpdate]
):
    """CRUD for `CompetitorAnalysis` with user-aware helpers."""

    def __init__(self) -> None:
        super().__init__(CompetitorAnalysis)

    async def create_with_user(
        self, db: AsyncSession, *, obj_in: CompetitorAnalysisCreate, user_id: int
    ) -> CompetitorAnalysis:
        data = obj_in.model_dump(exclude_unset=True)
        data.setdefault("status", "draft")
        data["created_by_id"] = user_id

        db_obj = self.model(**data)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def update_by_id_with_user(
        self,
        db: AsyncSession,
        *,
        id: Any,
        obj_in: CompetitorAnalysisUpdate | dict[str, Any],
        user_id: int,
    ) -> CompetitorAnalysis | None:
        existing = await self.get(db, id)
        if not existing:
            return None

        update_data = (
            obj_in.model_dump(exclude_unset=True) if hasattr(obj_in, "model_dump") else obj_in
        )
        for field, value in update_data.items():
            setattr(existing, field, value)
        existing.updated_by_id = user_id

        await db.commit()
        await db.refresh(existing)
        return existing

    async def soft_delete_with_user(self, db: AsyncSession, *, id: Any, user_id: int) -> bool:
        existing = await self.get(db, id)
        if not existing:
            return False
        existing.is_deleted = True
        existing.updated_by_id = user_id
        await db.commit()
        return True


class KeywordAnalysisCRUD(
    BaseCRUD[KeywordAnalysis, KeywordAnalysisCreate, KeywordAnalysisUpdate]
):
    """CRUD for `KeywordAnalysis` with user-aware helpers."""

    def __init__(self) -> None:
        super().__init__(KeywordAnalysis)

    async def create_with_user(
        self, db: AsyncSession, *, obj_in: KeywordAnalysisCreate, user_id: int
    ) -> KeywordAnalysis:
        data = obj_in.model_dump(exclude_unset=True)
        data.setdefault("status", "draft")
        data["created_by_id"] = user_id

        db_obj = self.model(**data)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def update_by_id_with_user(
        self,
        db: AsyncSession,
        *,
        id: Any,
        obj_in: KeywordAnalysisUpdate | dict[str, Any],
        user_id: int,
    ) -> KeywordAnalysis | None:
        existing = await self.get(db, id)
        if not existing:
            return None

        update_data = (
            obj_in.model_dump(exclude_unset=True) if hasattr(obj_in, "model_dump") else obj_in
        )
        for field, value in update_data.items():
            setattr(existing, field, value)
        existing.updated_by_id = user_id

        await db.commit()
        await db.refresh(existing)
        return existing

    async def soft_delete_with_user(self, db: AsyncSession, *, id: Any, user_id: int) -> bool:
        existing = await self.get(db, id)
        if not existing:
            return False
        existing.is_deleted = True
        existing.updated_by_id = user_id
        await db.commit()
        return True


# Export ready-to-use instances
crud_competitor_analyses = CompetitorAnalysisCRUD()
crud_keyword_analyses = KeywordAnalysisCRUD()


