from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from asyncpg.exceptions import UniqueViolationError
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction
from sqlalchemy.inspection import inspect as sa_inspect
from sqlalchemy.orm import attributes

from src.app.core.db.crud_base import BaseCRUD
from src.app.core.utils.common import get_lexorank, get_n_lexorank
from src.app.core.worker.tasks.unified_page_analysis import generate_page_content
from src.app.crud.document_relation import crud_document_relations
from src.app.models.enums import DocumentType
from src.app.models.seo import (
    Brief,
    ContentOptimization,
    EditablePageContent,
    PageContent,
    PageSnapshot,
)
from src.app.models.tenant import Tenant
from src.app.models.tracked_page import TrackedPage
from src.app.schemas.content_optimization import (
    ContentOptimizationCreate,
    ContentOptimizationUpdate,
    MultiPageContentCreate,
    PageContentCreate,
    PageContentReferencableUpdate,
    PageContentUpdate,
)


class ContentOptimizationCRUD(BaseCRUD[ContentOptimization, ContentOptimizationCreate, ContentOptimizationUpdate]):
    """CRUD for brief model."""

    async def create(self, db: AsyncSession, *, obj_in: ContentOptimizationCreate) -> ContentOptimization:
        """Create a new content optimization with a DocumentRelation to its Brief."""
        # Verify tenant exists
        if not obj_in.tenant_id:
            raise HTTPException(status_code=400, detail="tenant_id is required")

        if not obj_in.brief_id:
            raise HTTPException(status_code=400, detail="brief_id is required")

        tenant_query = select(Tenant).where(Tenant.id == obj_in.tenant_id)
        tenant = (await db.execute(tenant_query)).scalar_one_or_none()
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")

        brief_query = select(Brief).where(
            Brief.id == obj_in.brief_id, Brief.tenant_id == obj_in.tenant_id
        )
        brief = (await db.execute(brief_query)).scalar_one_or_none()
        if not brief:
            raise HTTPException(status_code=404, detail="Brief not found")

        obj_data = obj_in.model_dump()

        if not obj_data.get("title"):
            obj_data["title"] = brief.title
        if not obj_data.get("description"):
            obj_data["description"] = brief.description

        # Remove fields that are not DB columns
        brief_id = obj_data.pop("brief_id", None)
        obj_data.pop("brief", None)

        db_obj = self.model(**obj_data)

        # Set created_at with timezone
        now = datetime.now(UTC)
        db_obj.created_at = now
        db_obj.updated_at = now

        # Set created_by_id if not provided
        if not db_obj.created_by_id:
            raise HTTPException(status_code=400, detail="created_by_id is required")

        # Add to session and flush to get ID
        db.add(db_obj)
        await db.flush()

        # Create DocumentRelation to the Brief
        if brief_id:
            await crud_document_relations.create_relation(
                db,
                source_document_id=db_obj.id,
                target_document_id=brief_id,
                relation_type=DocumentType.BRIEF,
            )

        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def initialize_from_brief(
        self,
        db: AsyncSession,
        db_obj: ContentOptimization,
    ) -> ContentOptimization:
        """Ensure page_snapshot_id and page_contents are populated from the brief's latest snapshot.

        Safe to call multiple times (idempotent).
        """
        # If already initialized, nothing to do
        if db_obj.page_snapshot_id and db_obj.page_contents:
            return db_obj

        # Resolve brief_id via DocumentRelation
        brief_id = await crud_document_relations.get_target_document_id(
            db,
            source_document_id=db_obj.id,
            relation_type=DocumentType.BRIEF,
        )
        if not brief_id:
            return db_obj

        stmt_psidx = (
            select(PageSnapshot.id)
            .join(PageSnapshot.tracked_page)
            .where(TrackedPage.document_id == brief_id)
            .order_by(PageSnapshot.created_at.desc())
            .limit(1)
        )
        page_snapshot_id = (await db.execute(stmt_psidx)).scalar_one_or_none()

        if not page_snapshot_id:
            # Brief may still be processing or something failed; just return as-is
            return db_obj

        db_obj.page_snapshot_id = page_snapshot_id

        initial_page_contents = await self._get_initial_page_contents(
            db,
            content_optimization_id=db_obj.id,
            snapshot_id=page_snapshot_id,
        )
        if initial_page_contents:
            # 1) persist the children
            db.add_all(initial_page_contents)

            # 2) tell SQLAlchemy "this relationship is loaded with these values"
            #    without triggering lazy load:
            attributes.set_committed_value(
                db_obj, "page_contents", initial_page_contents
            )
        # Set status to draft
        db_obj.status = "draft"

        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_tenant(
        self, db: AsyncSession, *, tenant_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[ContentOptimization]:
        """Get briefs by tenant."""
        query = (
            select(self.model)
            .where(self.model.tenant_id == tenant_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def get_multi_by_owner(
        self, db: AsyncSession, *, owner_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[ContentOptimization]:
        """Get briefs by owner ID."""
        query = select(self.model).filter(self.model.created_by_id == owner_id).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def _get_initial_page_contents(
        self, db: AsyncSession, *, content_optimization_id: int, snapshot_id: int
    ) -> list[EditablePageContent] | None:
        """Create initial page contents for a content optimization."""
        # 1) Fetch source, immutable PageContent rows for that snapshot
        result_ref = await db.execute(
            select(PageContent)
            .where(
                PageContent.snapshot_id == snapshot_id,
                PageContent.is_deleted.is_(False),
            )
            .order_by(PageContent.position.asc())
        )
        reference_contents = result_ref.scalars().all()
        if not reference_contents:
            # Nothing to clone; treat as 404 so callers know there was no source
            reference_contents = await generate_page_content(snapshot_id=snapshot_id)
            if not reference_contents:
                raise HTTPException(
                    status_code=404, detail="No PageContent found for the snapshot"
                )

        # 2) Prepare column list to clone safely
        pc_mapper = sa_inspect(PageContent).mapper
        cloneable_cols = {col.key for col in pc_mapper.column_attrs}
        # Remove identity/audit/foreign-key fields we must override
        remove_keys = {
            "id",
            "document_id",
            "snapshot_id",
            "created_at",
            "updated_at",
            "is_deleted",
        }
        cloneable_cols -= remove_keys

        # 3) Build EditablePageContent instances
        now = datetime.now(UTC)
        items: list[EditablePageContent] = []
        for ref in reference_contents:
            data = {k: getattr(ref, k) for k in cloneable_cols}
            item = EditablePageContent(
                **data,
                document_id=content_optimization_id,
                is_deleted=False,
                created_at=now,
                updated_at=now,
            )
            items.append(item)

        return items


class PageContentCRUD(
    BaseCRUD[EditablePageContent, PageContentCreate, PageContentUpdate]
):
    """CRUD for page content model."""

    async def create(
        self, db: AsyncSession, *, obj_in: PageContentCreate
    ) -> EditablePageContent:
        """Create a new page content."""
        obj_data = obj_in.model_dump(exclude_unset=True)
        content_optimization_id = obj_data.get("content_optimization_id")

        result_co = await db.execute(
            select(ContentOptimization).where(
                ContentOptimization.id == content_optimization_id, ContentOptimization.is_deleted.is_(False)
            )
        )
        if not (content_optimization := result_co.scalar_one_or_none()):
            raise HTTPException(status_code=404, detail="ContentOptimization not found")
        obj_data["document_id"] = content_optimization.id

        prev_rank = obj_data.get("prev_position")
        next_rank = obj_data.get("next_position")
        obj_data.pop("prev_position", None)
        obj_data.pop("next_position", None)
        obj_data.pop("content_optimization_id", None)

        max_retries = 10
        db_obj: EditablePageContent | None = None
        async with db.begin_nested():
            for attempt in range(max_retries):
                new_rank = get_lexorank(prev_rank, next_rank)
                candidate = self.model(**{**obj_data, "position": new_rank})
                try:
                    async with db.begin_nested():
                        db.add(candidate)
                        await db.flush()
                    db_obj = candidate
                    break
                except (IntegrityError, UniqueViolationError):
                    prev_rank = new_rank
                    continue
                except Exception:
                    raise
        if db_obj is None:
            raise HTTPException(
                status_code=409,
                detail=f"Could not assign a unique position after {max_retries} attempts.",
            )
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def multi_get(
        self,
        db: AsyncSession,
        *,
        db_ids: Sequence[int],
        include_deleted: bool = False,
    ) -> Sequence[EditablePageContent]:
        """Get multiple page contents by IDs."""
        if not db_ids:
            return []

        uniq_ids = {int(i) for i in db_ids}
        query = select(self.model).where(self.model.id.in_(uniq_ids))
        if not include_deleted:
            query = query.where(self.model.is_deleted.is_(False))

        result = await db.execute(query)
        items = result.scalars().all()
        # Order items according to input IDs
        if not items or {item.id for item in items} != uniq_ids:
            raise HTTPException(
                status_code=404, detail="One or more PageContent items not found"
            )
        return sorted(items, key=lambda x: db_ids.index(x.id))

    async def multi_create(
        self,
        db: AsyncSession,
        *,
        obj_in: MultiPageContentCreate,
        content_optimization_id: int,
    ) -> Sequence[EditablePageContent]:
        """Create multiple page contents."""
        obj_ins = obj_in.page_contents
        prev_rank = obj_in.prev_position
        next_rank = obj_in.next_position
        result_co = await db.execute(
            select(ContentOptimization).where(
                ContentOptimization.id == content_optimization_id,
                ContentOptimization.is_deleted.is_(False),
            )
        )
        if not (content_optimization := result_co.scalar_one_or_none()):
            raise HTTPException(status_code=404, detail="ContentOptimization not found")

        items = []
        len_obj_ins = len(obj_ins)
        ranks = get_n_lexorank(prev_rank, next_rank, len_obj_ins)

        for obj, rank in zip(obj_ins, ranks):
            obj_data = obj.model_dump(exclude_unset=True)
            obj_data["document_id"] = content_optimization.id
            obj_data["position"] = rank
            obj_data.pop("prev_position", None)
            obj_data.pop("next_position", None)
            obj_data.pop("content_optimization_id", None)
            db_obj = self.model(**obj_data)
            items.append(db_obj)

        db.add_all(items)
        await db.commit()
        # TODO: Replace with bulk_refresh when SQLAlchemy supports it
        for item in items:
            await db.refresh(item)
        return items

    async def update(
        self,
        db: AsyncSession,
        *,
        db_obj: EditablePageContent,
        obj_in: PageContentUpdate | dict[str, Any],
    ) -> EditablePageContent:
        """Update an existing section block."""
        if isinstance(obj_in, PageContentUpdate):
            obj_in = obj_in.model_dump(exclude_unset=True)

        prev_rank = obj_in.get("prev_position")
        next_rank = obj_in.get("next_position")

        if prev_rank or next_rank:
            new_rank = get_lexorank(prev_rank, next_rank)
            obj_in["position"] = new_rank

        return await super().update(db=db, db_obj=db_obj, obj_in=obj_in)

    async def multi_update(
        self,
        db: AsyncSession,
        *,
        db_objs: Sequence[EditablePageContent],
        obj_ins: Sequence[PageContentReferencableUpdate],
    ) -> Sequence[EditablePageContent]:
        """Update multiple section blocks."""
        if len(db_objs) != len(obj_ins):
            raise ValueError("db_objs and obj_ins must have the same length")

        # Align db_objs to the order of obj_ins by id
        db_map = {o.id: o for o in db_objs}
        try:
            db_objs = [db_map[item.id] for item in obj_ins]
        except KeyError:
            raise ValueError("db_objs and obj_ins must reference the same IDs")

        if any(db_obj.id != obj_in.id for db_obj, obj_in in zip(db_objs, obj_ins)):
            raise ValueError("db_objs and obj_ins must be aligned by ID")

        updated_items: list[EditablePageContent] = []
        for db_obj, obj_in in zip(db_objs, obj_ins):
            # Validate into the update schema, then dump excluding unset fields
            data = PageContentUpdate.model_validate(
                obj_in.model_dump(exclude_unset=True)
            ).model_dump(exclude_unset=True)
            # Critically: don't allow id to be part of the update payload
            data.pop("id", None)

            updated_item = await self.update(db=db, db_obj=db_obj, obj_in=data)
            updated_items.append(updated_item)

        return updated_items

    async def multi_delete(
        self, db: AsyncSession | AsyncSessionTransaction, *, db_ids: Sequence[int]
    ) -> None | Sequence[EditablePageContent]:
        """Soft-delete multiple section blocks."""
        transaction: AsyncSessionTransaction | AsyncSession
        if isinstance(db, AsyncSessionTransaction):
            transaction = db
            db = db.session
        else:
            transaction = db.get_transaction() or db

        if not db_ids:
            return []

        uniq_ids = {int(i) for i in db_ids}
        stmt = (
            update(self.model)
            .where(self.model.id.in_(uniq_ids), self.model.is_deleted.is_(False))
            .values(is_deleted=True, updated_at=datetime.now(UTC))
            .returning(self.model.id)
        )
        result = await db.execute(stmt)
        deleted_items = result.scalars().all()
        if not deleted_items or not set(deleted_items) == uniq_ids:
            await transaction.rollback()
            raise HTTPException(
                status_code=404, detail="One or more PageContent items not found"
            )
        await db.commit()
        return None

    async def restore(self, db: AsyncSession, *, db_id: int) -> EditablePageContent:
        """Restore a soft-deleted section block."""
        if not (db_obj := await self.get(db, id=db_id, include_deleted=True)):
            raise HTTPException(status_code=404, detail="PageContent not found")

        if not db_obj.is_deleted:
            raise HTTPException(status_code=400, detail="PageContent is not deleted")

        db_obj.is_deleted = False
        db_obj.updated_at = datetime.now(UTC)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def multi_restore(
        self, db: AsyncSession, *, db_ids: Sequence[int]
    ) -> Sequence[EditablePageContent]:
        """Restore multiple soft-deleted section blocks."""
        if not db_ids:
            return []

        uniq_ids = {int(i) for i in db_ids}
        stmt = (
            update(self.model)
            .where(self.model.id.in_(uniq_ids), self.model.is_deleted.is_(True))
            .values(is_deleted=False, updated_at=datetime.now(UTC))
            .returning(self.model)
        )
        result = await db.execute(stmt)
        restored_items = result.scalars().all()
        if not restored_items or not {i.id for i in restored_items} == uniq_ids:
            await db.rollback()
            raise HTTPException(
                status_code=404, detail="One or more PageContent items not found"
            )
        await db.commit()
        return restored_items

    async def get_above_below(
        self,
        db: AsyncSession,
        *,
        db_obj: EditablePageContent,
        n: int = 1,
        section_type: str | None = None,
    ) -> tuple[Sequence[EditablePageContent], Sequence[EditablePageContent]]:
        """Get the sections immediately above and below the given section.

        If `section_type` is provided, restrict results to that type.
        """
        base_conditions = [
            self.model.document_id == db_obj.document_id,
            self.model.is_deleted.is_(False),
        ]
        if section_type is not None:
            base_conditions.append(self.model.type == section_type)

        above_query = (
            select(self.model)
            .where(*base_conditions, self.model.position < db_obj.position)
            .order_by(self.model.position.desc())
            .limit(n)
        )

        below_query = (
            select(self.model)
            .where(*base_conditions, self.model.position > db_obj.position)
            .order_by(self.model.position.asc())
            .limit(n)
        )

        above_result = await db.execute(above_query)
        below_result = await db.execute(below_query)

        above = above_result.scalars().all()
        below = below_result.scalars().all()

        return above, below

    async def get_above_below_by_position(
        self,
        db: AsyncSession,
        *,
        document_id: int,
        prev_position: str | None,
        next_position: str | None,
        n: int = 1,
    ) -> tuple[Sequence[EditablePageContent], Sequence[EditablePageContent]]:
        """Get the sections immediately above and below the given section."""
        above_query = (
            select(self.model)
            .where(
                self.model.document_id == document_id,
                self.model.position <= prev_position,
                self.model.is_deleted.is_(False),
            )
            .order_by(self.model.position.desc())
            .limit(n)
        )
        below_query = (
            select(self.model)
            .where(
                self.model.document_id == document_id,
                self.model.position >= next_position,
                self.model.is_deleted.is_(False),
            )
            .order_by(self.model.position.asc())
            .limit(n)
        )

        above_result = await db.execute(above_query)
        below_result = await db.execute(below_query)

        above = above_result.scalars().all()
        below = below_result.scalars().all()

        return above, below

    async def get_by_document(
        self, db: AsyncSession, *, document_id: int, skip: int = 0, limit: int = 2000
    ) -> Sequence[EditablePageContent]:
        """Get brief sections by brief ID."""
        query = (
            select(self.model)
            .where(
                self.model.document_id == document_id, self.model.is_deleted.is_(False)
            )
            .order_by(self.model.position.asc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()


crud_content_optimization = ContentOptimizationCRUD(ContentOptimization)
crud_page_content = PageContentCRUD(EditablePageContent)
