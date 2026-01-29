from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.seo import PageSnapshot, SnapshotHeading
from src.app.models.tracked_page import TrackedPage
from src.app.schemas.snapshot import (
    PageSnapshotCreate,
    PageSnapshotUpdate,
    SnapshotHeadingCreate,
    SnapshotHeadingUpdate,
)

# untested - consider removing
class PageSnapshotCRUD(BaseCRUD[PageSnapshot, PageSnapshotCreate, PageSnapshotUpdate]):
    """CRUD operations for PageSnapshot model."""

    async def create_with_owner(self, db: AsyncSession, *, obj_in: PageSnapshotCreate, owner_id: int) -> PageSnapshot:
        """Create a new page snapshot with owner."""
        # Validate tracked page if provided
        if obj_in.tracked_page_id:
            tracked_page = await db.get(TrackedPage, obj_in.tracked_page_id)
            if not tracked_page:
                raise HTTPException(status_code=404, detail="Tracked page not found")

        obj_in_data = obj_in.model_dump()

        # Ensure page_metadata is never null
        if obj_in_data.get("page_metadata") is None:
            obj_in_data["page_metadata"] = {}

        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    # TODO: consider removing or refactoring - not used anywhere
    async def get_by_tracked_page(
        self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[PageSnapshot]:
        """Get snapshots by tracked page ID."""
        query = select(self.model).filter(self.model.tracked_page_id == tracked_page_id).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def get_by_url(
        self, db: AsyncSession, *, url: str, skip: int = 0, limit: int = 100
    ) -> Sequence[PageSnapshot]:
        """Get snapshots by URL."""
        query = (
            select(self.model)
            .filter(self.model.url == url)
            .order_by(self.model.scraped_at.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    # TODO: consider removing or refactoring - not used anywhere
    async def get_latest_by_tracked_page(self, db: AsyncSession, *, tracked_page_id: int) -> PageSnapshot | None:
        """Get latest snapshot by tracked page ID."""
        query = (
            select(self.model)
            .filter(self.model.tracked_page_id == tracked_page_id)
            .order_by(self.model.created_at.desc())
            .limit(1)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    # TODO: consider removing or refactoring - not used anywhere
    async def compare_snapshots(
        self, db: AsyncSession, *, base_id: int, compare_id: int
    ) -> tuple[PageSnapshot, PageSnapshot, dict[str, Any]]:
        """Compare two snapshots and return differences."""
        base = await self.get(db, id=base_id)
        compare = await self.get(db, id=compare_id)

        if not base or not compare:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        # Compare page_metadata and content
        diff = {
            "content_diff": self._compare_content(base, compare),
            "page_metadata_diff": self._compare_page_metadata(base, compare),
            "heading_changes": self._compare_headings(base, compare),
        }

        return base, compare, diff

    def _compare_content(self, base: PageSnapshot, compare: PageSnapshot) -> dict[str, Any]:
        """Compare content between two snapshots."""
        # Implement content comparison logic
        return {}

    def _compare_page_metadata(self, base: PageSnapshot, compare: PageSnapshot) -> dict[str, Any]:
        """Compare page_metadata between two snapshots."""
        # Implement page_metadata comparison logic
        base_meta = base.page_metadata or {}
        compare_meta = compare.page_metadata or {}

        changes = {}
        all_keys = set(base_meta.keys()) | set(compare_meta.keys())

        for key in all_keys:
            base_value = base_meta.get(key)
            compare_value = compare_meta.get(key)

            if base_value != compare_value:
                changes[key] = {"old": base_value, "new": compare_value}

        return changes

    def _compare_headings(self, base: PageSnapshot, compare: PageSnapshot) -> dict[str, Any]:
        """Compare headings between two snapshots."""
        # Implement heading comparison logic
        return {}


# TODO: not used anywhere and untested - consider removing
class SnapshotHeadingCRUD(BaseCRUD[SnapshotHeading, SnapshotHeadingCreate, SnapshotHeadingUpdate]):
    """CRUD operations for SnapshotHeading model."""
    # TODO: not used anywhere and untested - consider removing
    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: SnapshotHeadingCreate, owner_id: int
    ) -> SnapshotHeading:
        """Create a new snapshot heading with owner."""
        # Check if snapshot exists
        snapshot = await db.get(PageSnapshot, obj_in.snapshot_id)
        if not snapshot:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_snapshot(
        self, db: AsyncSession, *, snapshot_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[SnapshotHeading]:
        """Get headings by snapshot ID."""
        query = (
            select(self.model)
            .filter(self.model.snapshot_id == snapshot_id)
            .order_by(self.model.position)
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()

    async def reorder_headings(
        self, db: AsyncSession, *, snapshot_id: int, heading_orders: Sequence[Mapping[str, int]]
    ) -> list[SnapshotHeading]:
        """Update heading positions in batch."""
        headings = await self.get_by_snapshot(db, snapshot_id=snapshot_id)
        heading_map = {h.id: h for h in headings}

        for order in heading_orders:
            heading_id = order.get("id")
            new_position = order.get("position")
            if heading_id in heading_map and new_position is not None:
                heading_map[heading_id].position = new_position

        await db.commit()
        return list(heading_map.values())


crud_snapshots = PageSnapshotCRUD(PageSnapshot)
crud_snapshot_headings = SnapshotHeadingCRUD(SnapshotHeading)
