"""Base class for database operations."""

from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.base_model import Base

ModelType = TypeVar("ModelType", bound=Base)
CreateSchemaType = TypeVar("CreateSchemaType", bound=BaseModel)
UpdateSchemaType = TypeVar("UpdateSchemaType", bound=BaseModel)


class BaseCRUD(Generic[ModelType, CreateSchemaType, UpdateSchemaType]):
    """Base class for CRUD operations.

    Implements basic SQLAlchemy operations.
    """

    def __init__(self, model: type[ModelType]):
        """CRUD object with default methods to Create, Read, Update, Delete (CRUD).

        **Parameters**
        * `model`: A SQLAlchemy model class
        * `schema`: A Pydantic model (schema) class
        """
        self.model = model

    async def get(self, db: AsyncSession, id: Any, *, include_deleted: bool = False) -> ModelType | None:
        """Get a single record by ID.

        Args:
            db: Database session
            id: Primary key value
            include_deleted: Whether to include soft-deleted records

        Returns:
            Model instance if found, None otherwise
        """
        query = select(self.model).where(self.model.id == id)
        if not include_deleted and hasattr(self.model, "is_deleted"):
            query = query.where(not_(self.model.is_deleted))

        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_multi(
        self, db: AsyncSession, *, skip: int = 0, limit: int = 100, include_deleted: bool = False
    ) -> Sequence[ModelType]:
        """Get multiple records with pagination.

        Args:
            db: Database session
            skip: Number of records to skip
            limit: Maximum number of records to return
            include_deleted: Whether to include soft-deleted records

        Returns:
            List of model instances
        """
        query = select(self.model).offset(skip).limit(limit)
        if not include_deleted and hasattr(self.model, "is_deleted"):
            query = query.where(not_(self.model.is_deleted))

        result = await db.execute(query)
        return result.scalars().all()

    async def create(self, db: AsyncSession, *, obj_in: CreateSchemaType) -> ModelType:
        """Create a new record.

        Args:
            db: Database session
            obj_in: Pydantic schema with creation data

        Returns:
            Created model instance
        """
        # TODO: exclude unset fields causing issues with non-nullable fields
        # if they are assigned default value in pydantic schema
        obj_data = obj_in.model_dump(exclude_unset=True)
        db_obj = self.model(**obj_data)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def update(
        self, db: AsyncSession, *, db_obj: ModelType, obj_in: UpdateSchemaType | dict[str, Any]
    ) -> ModelType:
        """Update a record.

        Args:
            db: Database session
            db_obj: Existing model instance to update
            obj_in: Update data (Pydantic schema or dict)

        Returns:
            Updated model instance
        """
        obj_data = jsonable_encoder(db_obj)
        update_data = obj_in.model_dump(exclude_unset=True) if isinstance(obj_in, BaseModel) else obj_in

        for field in obj_data:
            if field in update_data:
                setattr(db_obj, field, update_data[field])

        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def delete(self, db: AsyncSession, *, id: Any, hard_delete: bool = False) -> ModelType | None:
        """Delete a record.

        Args:
            db: Database session
            id: Primary key value
            hard_delete: If True, physically delete the record

        Returns:
            Deleted model instance or None
        """
        obj = await self.get(db, id)
        if not obj:
            return None

        if hard_delete:
            await db.delete(obj)
        else:
            # Soft delete if the model supports it
            if hasattr(obj, "is_deleted"):
                obj.is_deleted = True

        await db.commit()
        return obj

    async def exists(self, db: AsyncSession, id: Any, *, include_deleted: bool = False) -> bool:
        """Check if a record exists.

        Args:
            db: Database session
            id: Primary key value
            include_deleted: Whether to include soft-deleted records

        Returns:
            True if record exists, False otherwise
        """
        obj = await self.get(db, id, include_deleted=include_deleted)
        return obj is not None

    async def count(self, db: AsyncSession, *, include_deleted: bool = False) -> int:
        """Count records in the table.

        Args:
            db: Database session
            include_deleted: Whether to include soft-deleted records

        Returns:
            Count of records
        """
        stmt = select(func.count()).select_from(self.model)
        if not include_deleted and hasattr(self.model, "is_deleted"):
            stmt = stmt.where(not_(self.model.is_deleted))

        result = await db.execute(stmt)
        return result.scalar_one()
