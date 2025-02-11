from datetime import datetime
from typing import Optional

from fastcrud import FastCRUD
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.token_blacklist import TokenBlacklist


class TokenBlacklistCRUD(FastCRUD[TokenBlacklist, dict, dict, int, str, str]):
    """CRUD operations for TokenBlacklist model"""

    async def create(self, db: AsyncSession, *, token: str, expires_at: datetime) -> TokenBlacklist:
        """Create a new blacklisted token"""
        db_obj = TokenBlacklist(token=token, expires_at=expires_at)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def is_blacklisted(self, db: AsyncSession, *, token: str) -> bool:
        """Check if a token is blacklisted"""
        stmt = select(self.model).where(
            self.model.token == token,
            self.model.expires_at > datetime.utcnow()
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none() is not None


crud_token_blacklist = TokenBlacklistCRUD(model=TokenBlacklist) 