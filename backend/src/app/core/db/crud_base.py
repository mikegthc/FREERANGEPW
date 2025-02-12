from datetime import datetime
from typing import Any, Generic, Optional, Type, TypeVar, List, Dict

from fastapi import HTTPException
from fastcrud import FastCRUD
from pydantic import BaseModel
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from ...models.audit import EntityAudit, AuditAction
from .database import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class AuditableCRUD(FastCRUD[ModelType, CreateSchemaType, UpdateSchemaType, int, str, str], Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """Base class for CRUD operations with audit trail."""

    def __init__(self, model: Type[ModelType]):
        super().__init__(model=model)

    def _build_query(
        self,
        filters: Optional[Dict[str, Any]] = None,
        skip: int = 0,
        limit: int = 100,
        include_deleted: bool = False
    ) -> Select:
        """Build a base query with filters and pagination."""
        query = select(self.model)

        # Add is_deleted filter unless explicitly including deleted items
        if not include_deleted:
            query = query.where(self.model.is_deleted.is_(False))

        # Add any additional filters
        if filters:
            conditions = []
            for field, value in filters.items():
                if hasattr(self.model, field):
                    conditions.append(getattr(self.model, field) == value)
            if conditions:
                query = query.where(and_(*conditions))

        # Add pagination
        if skip:
            query = query.offset(skip)
        if limit:
            query = query.limit(limit)

        return query

    async def get_multi(
        self,
        db: AsyncSession,
        *,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[Dict[str, Any]] = None,
        include_deleted: bool = False
    ) -> List[ModelType]:
        """Get multiple records with filtering and pagination."""
        query = self._build_query(filters=filters, skip=skip, limit=limit, include_deleted=include_deleted)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_count(
        self,
        db: AsyncSession,
        *,
        filters: Optional[Dict[str, Any]] = None,
        include_deleted: bool = False
    ) -> int:
        """Get count of records with filtering."""
        query = self._build_query(filters=filters, include_deleted=include_deleted)
        result = await db.execute(query)
        return len(result.scalars().all())

    async def create(self, db: AsyncSession, *, obj_in: CreateSchemaType | dict, user_id: int) -> ModelType:
        """Create a new object with audit trail."""
        if isinstance(obj_in, dict):
            obj_in_data = obj_in
        else:
            obj_in_data = obj_in.model_dump()
            
        db_obj = self.model(**obj_in_data)
        db_obj.created_at = datetime.now()
        db_obj.updated_at = datetime.now()
        db.add(db_obj)
        await db.flush()  # Get the ID without committing

        # Create audit entry
        audit = EntityAudit(
            entity_type=self.model.__name__,
            entity_id=db_obj.id,
            user_id=user_id,
            action=AuditAction.CREATED,
            created_at=datetime.now()
        )
        db.add(audit)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def update(self, db: AsyncSession, *, db_obj: ModelType, obj_in: UpdateSchemaType | dict[str, Any], user_id: int) -> ModelType:
        """Update an object with audit trail."""
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.model_dump(exclude_unset=True)

        # Update the object
        for field in update_data:
            if hasattr(db_obj, field):
                setattr(db_obj, field, update_data[field])
        db_obj.updated_at = datetime.now()
        await db.flush()

        # Create audit entry
        audit = EntityAudit(
            entity_type=self.model.__name__,
            entity_id=db_obj.id,
            user_id=user_id,
            action=AuditAction.UPDATED,
            created_at=datetime.now()
        )
        db.add(audit)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def delete(self, db: AsyncSession, *, id: int, user_id: int) -> ModelType:
        """Soft delete an object with audit trail."""
        obj = await self.get(db=db, id=id)
        if not obj:
            raise HTTPException(status_code=404, detail=f"{self.model.__name__} not found")

        # Soft delete
        obj.is_deleted = True
        obj.deleted_at = datetime.now()
        obj.updated_at = datetime.now()
        await db.flush()

        # Create audit entry
        audit = EntityAudit(
            entity_type=self.model.__name__,
            entity_id=obj.id,
            user_id=user_id,
            action=AuditAction.DELETED,
            created_at=datetime.now()
        )
        db.add(audit)
        await db.commit()
        await db.refresh(obj)
        return obj

    async def restore(self, db: AsyncSession, *, id: int, user_id: int) -> ModelType:
        """Restore a soft-deleted object."""
        obj = await self.get(db=db, id=id)
        if not obj:
            raise HTTPException(status_code=404, detail=f"{self.model.__name__} not found")

        # Restore
        obj.is_deleted = False
        obj.deleted_at = None
        obj.updated_at = datetime.now()
        await db.flush()

        # Create audit entry
        audit = EntityAudit(
            entity_type=self.model.__name__,
            entity_id=obj.id,
            user_id=user_id,
            action="restored",  # Custom action
            created_at=datetime.now()
        )
        db.add(audit)
        await db.commit()
        await db.refresh(obj)
        return obj 