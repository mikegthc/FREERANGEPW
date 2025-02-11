from typing import Optional

from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.tier import Tier
from ..schemas.tier import TierCreate, TierUpdate


class TierCRUD(FastCRUD[Tier, TierCreate, TierUpdate, int, str, str]):
    """CRUD operations for Tier model"""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Optional[Tier]:
        """Get a tier by name"""
        stmt = select(self.model).where(self.model.name == name)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


crud_tiers = TierCRUD(model=Tier)
