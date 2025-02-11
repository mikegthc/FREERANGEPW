from typing import Any, List, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import deps
from app.crud.snapshot import page_snapshot, snapshot_heading
from app.models.user import User
from app.schemas.snapshot import (
    PageSnapshotCreate,
    PageSnapshotUpdate,
    PageSnapshotResponse,
    PageSnapshotListResponse,
    SnapshotHeadingCreate,
    SnapshotHeadingUpdate,
    SnapshotHeadingResponse,
    SnapshotHeadingListResponse,
    PageSnapshotComparisonResponse,
)

router = APIRouter()


@router.post("/snapshots", response_model=PageSnapshotResponse)
async def create_snapshot(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_in: PageSnapshotCreate,
) -> Any:
    """Create new page snapshot."""
    snapshot_obj = await page_snapshot.create_with_owner(
        db=db, obj_in=snapshot_in, owner_id=current_user.id
    )
    return snapshot_obj


@router.get("/snapshots", response_model=PageSnapshotListResponse)
async def list_snapshots(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    tracked_page_id: int = Query(None),
    url: str = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List page snapshots."""
    if tracked_page_id:
        snapshots = await page_snapshot.get_by_tracked_page(
            db=db, tracked_page_id=tracked_page_id, skip=skip, limit=limit
        )
    elif url:
        snapshots = await page_snapshot.get_by_url(
            db=db, url=url, skip=skip, limit=limit
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Either tracked_page_id or url must be provided",
        )

    total = await page_snapshot.count(db=db)
    return {
        "total": total,
        "items": snapshots,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/snapshots/{snapshot_id}", response_model=PageSnapshotResponse)
async def get_snapshot(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
) -> Any:
    """Get snapshot by ID."""
    snapshot_obj = await page_snapshot.get(db=db, id=snapshot_id)
    if not snapshot_obj:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return snapshot_obj


@router.get("/snapshots/{snapshot_id}/compare/{compare_id}", response_model=PageSnapshotComparisonResponse)
async def compare_snapshots(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
    compare_id: int,
) -> Any:
    """Compare two snapshots."""
    base, compare, diff = await page_snapshot.compare_snapshots(
        db=db, base_id=snapshot_id, compare_id=compare_id
    )
    return {
        "base_snapshot": base,
        "compare_snapshot": compare,
        "content_diff": diff["content_diff"],
        "metadata_diff": diff["metadata_diff"],
        "heading_changes": diff["heading_changes"],
    }


@router.put("/snapshots/{snapshot_id}", response_model=PageSnapshotResponse)
async def update_snapshot(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
    snapshot_in: PageSnapshotUpdate,
) -> Any:
    """Update snapshot."""
    snapshot_obj = await page_snapshot.get(db=db, id=snapshot_id)
    if not snapshot_obj:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    snapshot_obj = await page_snapshot.update(
        db=db,
        db_obj=snapshot_obj,
        obj_in=snapshot_in,
        updated_by_id=current_user.id,
    )
    return snapshot_obj


@router.delete("/snapshots/{snapshot_id}")
async def delete_snapshot(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
) -> Any:
    """Delete snapshot."""
    snapshot_obj = await page_snapshot.get(db=db, id=snapshot_id)
    if not snapshot_obj:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    await page_snapshot.delete(db=db, id=snapshot_id)
    return {"status": "success"}


# Snapshot Heading endpoints
@router.post("/snapshot-headings", response_model=SnapshotHeadingResponse)
async def create_snapshot_heading(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    heading_in: SnapshotHeadingCreate,
) -> Any:
    """Create new snapshot heading."""
    heading_obj = await snapshot_heading.create_with_owner(
        db=db, obj_in=heading_in, owner_id=current_user.id
    )
    return heading_obj


@router.get("/snapshots/{snapshot_id}/headings", response_model=SnapshotHeadingListResponse)
async def list_snapshot_headings(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List headings for a snapshot."""
    headings = await snapshot_heading.get_by_snapshot(
        db=db, snapshot_id=snapshot_id, skip=skip, limit=limit
    )
    total = await snapshot_heading.count(
        db=db,
        filters=[snapshot_heading.model.snapshot_id == snapshot_id],
    )
    return {
        "total": total,
        "items": headings,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.put("/snapshot-headings/{heading_id}", response_model=SnapshotHeadingResponse)
async def update_snapshot_heading(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    heading_id: int,
    heading_in: SnapshotHeadingUpdate,
) -> Any:
    """Update snapshot heading."""
    heading_obj = await snapshot_heading.get(db=db, id=heading_id)
    if not heading_obj:
        raise HTTPException(status_code=404, detail="Snapshot heading not found")
    heading_obj = await snapshot_heading.update(
        db=db,
        db_obj=heading_obj,
        obj_in=heading_in,
        updated_by_id=current_user.id,
    )
    return heading_obj


@router.delete("/snapshot-headings/{heading_id}")
async def delete_snapshot_heading(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    heading_id: int,
) -> Any:
    """Delete snapshot heading."""
    heading_obj = await snapshot_heading.get(db=db, id=heading_id)
    if not heading_obj:
        raise HTTPException(status_code=404, detail="Snapshot heading not found")
    await snapshot_heading.delete(db=db, id=heading_id)
    return {"status": "success"}


@router.put("/snapshots/{snapshot_id}/reorder-headings", response_model=List[SnapshotHeadingResponse])
async def reorder_snapshot_headings(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    snapshot_id: int,
    heading_orders: List[Dict[str, int]],
) -> Any:
    """Reorder snapshot headings."""
    return await snapshot_heading.reorder_headings(
        db=db, snapshot_id=snapshot_id, heading_orders=heading_orders
    ) 