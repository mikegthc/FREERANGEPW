from fastapi import APIRouter, Depends, HTTPException, status, Request
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.db.database import get_db
from app.models.serp import SerpQuery, SerpEntry, CompetitorPage
from app.schemas.serp import (
    SerpQueryCreate,
    SerpQueryResponse,
    SerpEntryCreate,
    SerpEntryResponse,
)
from app.schemas.competitor import CompetitorPageCreate, CompetitorPageOut, CompetitorPageUpdate
from pydantic import BaseModel
import logging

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

class SerpSearchResponse(BaseModel):
    job_id: str
    message: str

@router.post("/", response_model=SerpSearchResponse)
async def trigger_serp_search(brief_id: int, request: Request):
    """
    Trigger a SERPAPI search for the given Brief ID.
    The ARQ task uses the Brief's focus keyword, country, and language to search via SERPAPI.
    Returns the ARQ job id for tracking.
    """
    try:
        # Assuming your FastAPI app state holds a connected ARQ redis client under "arq_redis"
        job = await request.app.state.arq_redis.enqueue_job("serp_api_search", brief_id)
        return SerpSearchResponse(job_id=job.job_id, message="SERP search queued")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
