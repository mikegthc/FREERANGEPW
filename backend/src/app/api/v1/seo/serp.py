from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks
from fastapi.routing import APIRoute, deprecated
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from datetime import datetime, UTC
import logging
import asyncio

from src.app.core.db.database import get_db
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot
from src.app.models.seo import Brief
from src.app.models.user import User
from src.app.api.dependencies import get_current_user
from src.app.schemas.serp import (
    SerpQueryCreate,
    SerpQueryResponse,
    SerpEntryCreate,
    SerpEntryResponse,
    SerpSearchResponse,
    SerpSearchRequest,
    SerpSearchStatus,
)
from src.app.schemas.competitor import CompetitorPageCreate, CompetitorPageOut, CompetitorPageUpdate

logger = logging.getLogger(__name__)

router = APIRouter(tags=["SERP & Competitors"])

@router.get("/serp_queries", response_model=List[SerpQueryResponse])
async def get_serp_queries(db: AsyncSession = Depends(get_db)):
    """Get all SERP queries with their entries."""
    stmt = (
        select(SerpQuery)
        .options(selectinload(SerpQuery.serp_entries))
        .order_by(SerpQuery.created_at.desc())
    )
    result = await db.execute(stmt)
    return result.scalars().all()

@router.post("/serp_queries", response_model=SerpQueryResponse, status_code=status.HTTP_201_CREATED)
async def create_serp_query(query_data: SerpQueryCreate, db: AsyncSession = Depends(get_db)):
    new_query = SerpQuery(
        brief_id=query_data.brief_id,
        query=query_data.query,
        location=query_data.location,
        language=query_data.language,
        device=query_data.device
    )
    db.add(new_query)
    await db.commit()
    await db.refresh(new_query)
    return new_query

@router.get("/serp_queries/{query_id}/entries", response_model=List[SerpEntryResponse])
async def get_serp_entries(query_id: int, db: AsyncSession = Depends(get_db)):
    """Get all entries for a specific SERP query."""
    try:
        # First verify the query exists
        stmt = select(SerpQuery).where(SerpQuery.id == query_id)
        result = await db.execute(stmt)
        query = result.scalar_one_or_none()
        if not query:
            raise HTTPException(status_code=404, detail="SERP Query not found")
        
        # Get entries with proper relationship loading
        stmt = (
            select(SerpEntry)
            .where(SerpEntry.serp_query_id == query_id)
            .options(
                selectinload(SerpEntry.competitor_page),
                selectinload(SerpEntry.serp_query)
            )
            .order_by(SerpEntry.rank)
        )
        result = await db.execute(stmt)
        entries = result.unique().scalars().all()
        
        # Log the entries for debugging
        logger.info(f"Found {len(entries)} entries for SERP query {query_id}")
        for entry in entries:
            logger.debug(f"Entry {entry.id}: rank={entry.rank}, url={entry.url}, snippet={entry.snippet}")
        
        return entries
    except Exception as e:
        logger.error(f"Error getting SERP entries for query {query_id}: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error getting SERP entries: {str(e)}"
        )

@router.post("/serp_queries/{query_id}/entries", response_model=SerpEntryResponse, status_code=status.HTTP_201_CREATED)
async def create_serp_entry(query_id: int, entry_data: SerpEntryCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(SerpQuery).filter(SerpQuery.id == query_id)
    )
    db_query = result.scalar_one_or_none()
    if not db_query:
        raise HTTPException(status_code=404, detail="SERP Query not found")
    
    new_entry = SerpEntry(
        serp_query_id=query_id,
        competitor_page_id=entry_data.competitor_page_id,
        rank=entry_data.rank,
        url=entry_data.url,
        domain=entry_data.domain,
        snippet=entry_data.snippet
    )
    db.add(new_entry)
    await db.commit()
    await db.refresh(new_entry)
    return new_entry

@router.get("/competitor_pages", response_model=List[CompetitorPageOut])
async def get_competitor_pages(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(CompetitorPage))
    return result.scalars().all()

@router.post("/competitor_pages", response_model=CompetitorPageOut, status_code=status.HTTP_201_CREATED)
async def create_competitor_page(page_data: CompetitorPageCreate, db: AsyncSession = Depends(get_db)):
    new_page = CompetitorPage(
        url=page_data.url,
        domain=page_data.domain,
        is_active=page_data.is_active,
        metadata=page_data.metadata
    )
    db.add(new_page)
    await db.commit()
    await db.refresh(new_page)
    return new_page

@router.put("/competitor_pages/{page_id}", response_model=CompetitorPageOut)
async def update_competitor_page(page_id: int, page_data: CompetitorPageUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(CompetitorPage).filter(CompetitorPage.id == page_id)
    )
    db_page = result.scalar_one_or_none()
    if not db_page:
        raise HTTPException(status_code=404, detail="Competitor page not found")
    
    if page_data.url is not None:
        db_page.url = page_data.url
    if page_data.domain is not None:
        db_page.domain = page_data.domain
    if page_data.is_active is not None:
        db_page.is_active = page_data.is_active
    if page_data.metadata is not None:
        db_page.metadata = page_data.metadata
    
    await db.commit()
    await db.refresh(db_page)
    return db_page

@router.post("/", response_model=SerpSearchResponse, deprecated=True)
async def trigger_serp_search(
    brief_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    [DEPRECATED] Use /briefs/{brief_id}/process instead.
    This endpoint will be removed in the next major version.
    
    Trigger a SERPAPI search for the given Brief ID.
    """
    logger.warning("Using deprecated SERP endpoint. Please use /briefs/{brief_id}/process instead")
    try:
        # Verify brief exists and user has access
        stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
        result = await db.execute(stmt)
        brief = result.scalar_one_or_none()
        
        if not brief:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Brief {brief_id} not found"
            )
        
        # Check if user has access to this brief's project
        if not current_user.is_superuser:
            # TODO: Add project/tenant access check here
            pass

        # Start the processing pipeline
        job = await request.app.state.arq_redis.enqueue_job(
            "process_brief",  # Use the new process_brief function instead
            brief_id,
            _job_id=f"brief_process_{brief_id}_{int(datetime.now(UTC).timestamp())}"
        )

        return SerpSearchResponse(
            job_id=job.job_id,
            message="SERP search queued (deprecated endpoint)",
            status=SerpSearchStatus.PENDING
        )

    except Exception as e:
        logger.error(f"Error triggering SERP search for brief {brief_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error triggering SERP search: {str(e)}"
        )

async def schedule_competitor_scraping(redis, brief_id: int):
    """Schedule competitor page scraping after SERP results are in."""
    try:
        # Wait for SERP results (up to 60 seconds)
        for _ in range(30):  # 30 * 2 seconds = 60 seconds total
            async with async_session() as session:
                # Check for SERP entries
                stmt = (
                    select(SerpEntry)
                    .join(SerpQuery)
                    .where(SerpQuery.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                entries = result.scalars().all()
                
                if entries:
                    # Found entries, schedule scraping for each competitor page
                    for entry in entries:
                        if entry.competitor_page_id:
                            await redis.enqueue_job(
                                'competitor_page_scrape',
                                entry.competitor_page_id,
                                _job_id=f"scrape_{entry.competitor_page_id}_{int(datetime.now(UTC).timestamp())}"
                            )
                    return
            
            await asyncio.sleep(2)  # Wait 2 seconds before checking again
            
    except Exception as e:
        logger.error(f"Error scheduling competitor scraping for brief {brief_id}: {str(e)}")
        # Don't raise exception since this is a background task
