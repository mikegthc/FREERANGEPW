from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.seo import (
    Document,
    DocumentResource,
)
from src.app.schemas.document_base import (
    DocumentCreate,
    DocumentUpdate,
)
from src.app.schemas.document_resource import (
    DocumentResourceCreate,
    DocumentResourceUpdate,
)


class DocumentCRUD(BaseCRUD[Document, DocumentCreate, DocumentUpdate]):
    """CRUD for document model."""

    ...


class DocumentResourceCRUD(BaseCRUD[DocumentResource, DocumentResourceCreate, DocumentResourceUpdate]):
    """CRUD for document resource model."""

    async def get_by_document(
        self, db: AsyncSession, *, document_id: int
    ) -> Sequence[DocumentResource]:
        """Get document resources by document ID."""
        query = (
            select(self.model)
            .where(self.model.document_id == document_id, self.model.is_deleted.is_(False))
            .order_by(self.model.created_at.desc())
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_all_by_type(
        self, db: AsyncSession, *, document_id: int, resource_type: str
    ) -> Sequence[DocumentResource]:
        """Get document resources by document ID."""
        query = (
            select(self.model)
            .where(
                self.model.document_id == document_id,
                self.model.is_deleted.is_(False),
                self.model.resource_type == resource_type,
            )
            .order_by(self.model.created_at.desc())
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_latest_by_type(
        self, db: AsyncSession, *, document_id: int, resource_type: str
    ) -> DocumentResource | None:
        """Get document resources by document ID."""
        query = (
            select(self.model)
            .where(self.model.document_id == document_id, self.model.is_deleted.is_(False), self.model.resource_type == resource_type)
            .order_by(self.model.created_at.desc())
            .limit(1)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()


crud_document_resources = DocumentResourceCRUD(DocumentResource)
crud_documents = DocumentCRUD(Document)
