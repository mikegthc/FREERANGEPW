from typing import List, Optional

from sqlalchemy import and_, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import FastCRUD
from src.app.models.audit import EntityAudit
from src.app.schemas.audit import EntityAuditCreate, EntityAuditUpdate


class EntityAuditCRUD(FastCRUD[
    EntityAudit,  # Model
    EntityAuditCreate,  # CreateSchema
    EntityAuditUpdate,  # UpdateSchema
    int,  # PKType
    str,  # SchemaToSelect
    str,  # SchemaToExclude
]):
    async def get_by_entity(
        self,
        db: AsyncSession,
        *,
        entity_type: str,
        entity_id: int,
        skip: int = 0,
        limit: int = 100,
    ) -> List[EntityAudit]:
        """Get audit entries for a specific entity."""
        query = select(self.model).where(
            and_(
                self.model.entity_type == entity_type,
                self.model.entity_id == entity_id
            )
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def count(
        self,
        db: AsyncSession,
        *,
        filters: List = None
    ) -> int:
        """Get count of audit entries."""
        query = select(func.count()).select_from(self.model)
        if filters:
            for filter_condition in filters:
                query = query.where(filter_condition)
        result = await db.execute(query)
        return result.scalar_one()


entity_audit = EntityAuditCRUD(EntityAudit) 