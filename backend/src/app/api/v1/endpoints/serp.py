from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import deps
from app.crud.serp import serp_query, serp_entry
from app.models.user import User
from app.schemas.serp import (
    SerpQueryCreate,
    SerpQueryUpdate,
    SerpQueryResponse,
    SerpQueryListResponse,
    SerpEntryCreate,
    SerpEntryUpdate,
    SerpEntryResponse,
    SerpEntryListResponse,
    SerpHistoricalDataResponse,
    SerpCompetitorAnalysisResponse,
)

router = APIRouter()


@router.post("/serp-queries", response_model=SerpQueryResponse)
async def create_serp_query(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_in: SerpQueryCreate,
) -> Any:
    """Create new SERP query."""
    query_obj = await serp_query.create_with_owner(
        db=db, obj_in=query_in, owner_id=current_user.id
    )
    return query_obj


@router.get("/serp-queries", response_model=SerpQueryListResponse)
async def list_serp_queries(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    project_id: int = Query(None),
    query_text: str = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List SERP queries."""
    if project_id:
        queries = await serp_query.get_by_project(
            db=db, project_id=project_id, skip=skip, limit=limit
        )
    elif query_text:
        queries = await serp_query.get_by_query_text(
            db=db, query_text=query_text, skip=skip, limit=limit
        )
    else:
        raise HTTPException(
            status_code=400,
            detail="Either project_id or query_text must be provided",
        )

    total = await serp_query.count(db=db)
    return {
        "total": total,
        "items": queries,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/serp-queries/{query_id}", response_model=SerpQueryResponse)
async def get_serp_query(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_id: int,
) -> Any:
    """Get SERP query by ID."""
    query_obj = await serp_query.get(db=db, id=query_id)
    if not query_obj:
        raise HTTPException(status_code=404, detail="SERP query not found")
    return query_obj


@router.get("/serp-queries/historical/{query_text}", response_model=SerpHistoricalDataResponse)
async def get_historical_data(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_text: str,
    timeframe: str = Query("1m", regex="^(1d|1w|1m|3m|6m|1y)$"),
) -> Any:
    """Get historical SERP data for a query."""
    return await serp_query.get_historical_data(
        db=db, query_text=query_text, timeframe=timeframe
    )


@router.put("/serp-queries/{query_id}", response_model=SerpQueryResponse)
async def update_serp_query(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_id: int,
    query_in: SerpQueryUpdate,
) -> Any:
    """Update SERP query."""
    query_obj = await serp_query.get(db=db, id=query_id)
    if not query_obj:
        raise HTTPException(status_code=404, detail="SERP query not found")
    query_obj = await serp_query.update(
        db=db,
        db_obj=query_obj,
        obj_in=query_in,
        updated_by_id=current_user.id,
    )
    return query_obj


@router.delete("/serp-queries/{query_id}")
async def delete_serp_query(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_id: int,
) -> Any:
    """Delete SERP query."""
    query_obj = await serp_query.get(db=db, id=query_id)
    if not query_obj:
        raise HTTPException(status_code=404, detail="SERP query not found")
    await serp_query.delete(db=db, id=query_id)
    return {"status": "success"}


# SERP Entry endpoints
@router.post("/serp-entries", response_model=SerpEntryResponse)
async def create_serp_entry(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    entry_in: SerpEntryCreate,
) -> Any:
    """Create new SERP entry."""
    entry_obj = await serp_entry.create_with_owner(
        db=db, obj_in=entry_in, owner_id=current_user.id
    )
    return entry_obj


@router.get("/serp-queries/{query_id}/entries", response_model=SerpEntryListResponse)
async def list_serp_entries(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    query_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List SERP entries for a query."""
    entries = await serp_entry.get_by_query(
        db=db, query_id=query_id, skip=skip, limit=limit
    )
    total = await serp_entry.count(
        db=db,
        filters=[serp_entry.model.serp_query_id == query_id],
    )
    return {
        "total": total,
        "items": entries,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/serp-entries/domain/{domain}", response_model=SerpCompetitorAnalysisResponse)
async def get_competitor_analysis(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    domain: str,
) -> Any:
    """Get competitor analysis for a domain."""
    return await serp_entry.get_competitor_analysis(db=db, domain=domain)


@router.put("/serp-entries/{entry_id}", response_model=SerpEntryResponse)
async def update_serp_entry(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    entry_id: int,
    entry_in: SerpEntryUpdate,
) -> Any:
    """Update SERP entry."""
    entry_obj = await serp_entry.get(db=db, id=entry_id)
    if not entry_obj:
        raise HTTPException(status_code=404, detail="SERP entry not found")
    entry_obj = await serp_entry.update(
        db=db,
        db_obj=entry_obj,
        obj_in=entry_in,
        updated_by_id=current_user.id,
    )
    return entry_obj


@router.delete("/serp-entries/{entry_id}")
async def delete_serp_entry(
    *,
    db: AsyncSession = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    entry_id: int,
) -> Any:
    """Delete SERP entry."""
    entry_obj = await serp_entry.get(db=db, id=entry_id)
    if not entry_obj:
        raise HTTPException(status_code=404, detail="SERP entry not found")
    await serp_entry.delete(db=db, id=entry_id)
    return {"status": "success"} 