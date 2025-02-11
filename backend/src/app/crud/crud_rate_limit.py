from typing import List, Optional

from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.rate_limit import RateLimit
from ..schemas.rate_limit import RateLimitCreate, RateLimitUpdate


class RateLimitCRUD(FastCRUD[RateLimit, RateLimitCreate, RateLimitUpdate, int, str, str]):
    """CRUD operations for RateLimit model"""

    async def get_by_tier(self, db: AsyncSession, *, tier_id: int, skip: int = 0, limit: int = 100) -> List[RateLimit]:
        """Get all rate limits for a tier"""
        stmt = (
            select(self.model)
            .where(self.model.tier_id == tier_id)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(stmt)
        return result.scalars().all()

    async def get_by_tier_and_id(self, db: AsyncSession, *, tier_id: int, id: int) -> Optional[RateLimit]:
        """Get a rate limit by tier and ID"""
        stmt = select(self.model).where(
            self.model.tier_id == tier_id,
            self.model.id == id
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


crud_rate_limits = RateLimitCRUD(model=RateLimit)
