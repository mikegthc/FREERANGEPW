from collections.abc import Sequence

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.enums import DocumentType
from src.app.models.seo import Document, DocumentRelation
from src.app.schemas.document_relation import DocumentRelationCreate


class _DocumentRelationUpdate(BaseModel):
    """Placeholder update schema (relations are generally immutable)."""

    ...


class DocumentRelationCRUD(
    BaseCRUD[DocumentRelation, DocumentRelationCreate, _DocumentRelationUpdate]
):
    """CRUD for document relations."""

    async def get_by_source(
        self,
        db: AsyncSession,
        *,
        source_document_id: int,
        relation_type: DocumentType | None = None,
    ) -> Sequence[DocumentRelation]:
        """Get all relations where the given document is the source."""
        query = select(self.model).where(
            self.model.source_document_id == source_document_id,
            self.model.is_deleted.is_(False),
        )
        if relation_type:
            query = query.where(self.model.relation_type == relation_type)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_by_target(
        self,
        db: AsyncSession,
        *,
        target_document_id: int,
        relation_type: DocumentType | None = None,
    ) -> Sequence[DocumentRelation]:
        """Get all relations where the given document is the target."""
        query = select(self.model).where(
            self.model.target_document_id == target_document_id,
            self.model.is_deleted.is_(False),
        )
        if relation_type:
            query = query.where(self.model.relation_type == relation_type)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_target_document_id(
        self,
        db: AsyncSession,
        *,
        source_document_id: int,
        relation_type: DocumentType,
    ) -> int | None:
        """Get the target document ID for a specific relation type (one-to-one pattern)."""
        query = select(self.model.target_document_id).where(
            self.model.source_document_id == source_document_id,
            self.model.relation_type == relation_type,
            self.model.is_deleted.is_(False),
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def create_relation(
        self,
        db: AsyncSession,
        *,
        source_document_id: int,
        target_document_id: int,
        relation_type: DocumentType,
    ) -> DocumentRelation:
        """Create a new document relation (idempotent — returns existing if found)."""
        if source_document_id == target_document_id:
            raise HTTPException(
                status_code=400, detail="A document cannot relate to itself"
            )

        # Validate same tenant
        source = await db.get(Document, source_document_id)
        target = await db.get(Document, target_document_id)
        if not source or not target:
            raise HTTPException(
                status_code=404, detail="Source or target document not found"
            )
        if source.tenant_id != target.tenant_id:
            raise HTTPException(
                status_code=400,
                detail="Cannot relate documents from different tenants",
            )

        # Check for existing (including soft-deleted)
        existing_result = await db.execute(
            select(self.model).where(
                self.model.source_document_id == source_document_id,
                self.model.target_document_id == target_document_id,
                self.model.relation_type == relation_type,
            )
        )
        if found := existing_result.scalar_one_or_none():
            if found.is_deleted:
                found.is_deleted = False
                await db.flush()
            return found

        obj = self.model(
            source_document_id=source_document_id,
            target_document_id=target_document_id,
            relation_type=relation_type,
        )
        db.add(obj)
        await db.flush()
        return obj


crud_document_relations = DocumentRelationCRUD(DocumentRelation)
