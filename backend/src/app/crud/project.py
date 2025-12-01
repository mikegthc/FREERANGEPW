from collections.abc import Sequence

from sqlalchemy import func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.enums import DocumentType
from src.app.models.seo import (
    Document,
    Project,
)
from src.app.schemas.project import (
    ProjectCreate,
    ProjectUpdate,
)


class ProjectCRUD(BaseCRUD[Project, ProjectCreate, ProjectUpdate]):
    """CRUD for project model."""

    async def get_document_histograms(
        self,
        db: AsyncSession,
        project_ids: Sequence[int],
        *,
        include_deleted: bool = False,
    ) -> dict[int, dict[DocumentType, int]]:
        """Return {project_id: {document_type: count}} for given projects."""

        if not project_ids:
            return {}

        stmt = (
            select(Document.project_id, Document.type, func.count(Document.id))
            .where(Document.project_id.in_(project_ids))
            .group_by(Document.project_id, Document.type)
        )

        if not include_deleted and hasattr(Document, "is_deleted"):
            stmt = stmt.where(not_(Document.is_deleted))

        rows = (await db.execute(stmt)).all()  # list of (project_id, type, count)

        histograms: dict[int, dict[DocumentType, int]] = {}
        for project_id, doc_type, count in rows:
            project_hist = histograms.setdefault(project_id, {})
            project_hist[doc_type] = count

        return histograms


    async def delete(self, db: AsyncSession, *, id: int, hard_delete: bool = False) -> Project | None:
        # Update the project_id to null in documents before deleting the project
        query = select(Document).where(Document.project_id == id, Document.is_deleted.is_(False))
        result = await db.execute(query)
        documents = result.scalars().all()
        for document in documents:
            document.project_id = None
        await db.commit()
        return await super().delete(db, id=id, hard_delete=hard_delete)


crud_projects = ProjectCRUD(Project)
