from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.app.core.db.database import get_db
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import PageSnapshot
from src.app.schemas.tracked_page import TrackedPageCreate, TrackedPageOut, TrackedPageUpdate, PageSnapshotCreate, PageSnapshotOut

router = APIRouter()

@router.get("/", response_model=List[TrackedPageOut])
async def get_tracked_pages(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TrackedPage).where(TrackedPage.is_deleted == False)
    )
    pages = result.scalars().all()
    return pages

import logging

logger = logging.getLogger(__name__)

@router.post("/", response_model=TrackedPageOut, status_code=status.HTTP_201_CREATED)
async def create_tracked_page(page: TrackedPageCreate, db: AsyncSession = Depends(get_db)):
    logger.info(f"Creating tracked page with data: {page.dict()}")
    try:
        # Log the processed enum values
        logger.info(f"Processed values - Language: {page.language_value}, Type: {page.page_type_value}, Status: {page.status_value}")
        
        new_page = TrackedPage(
            tenant_id=page.tenant_id,
            main_url=page.main_url,
            language=page.language_value,
            page_type=page.page_type_value,
            status=page.status_value,
            kpi_data=page.kpi_data,
            brief_id=page.brief_id,
            title=page.title or page.main_url,  # Use title if provided, otherwise use main_url
            description=page.description,
            is_deleted=False
        )
        
        # Log the created model instance
        logger.info(f"Created TrackedPage instance: {new_page.__dict__}")
        
        db.add(new_page)
        await db.commit()
        await db.refresh(new_page)
        return new_page
    except Exception as e:
        await db.rollback()
        logger.error(f"Error creating tracked page: {str(e)}", exc_info=True)  # Added full traceback
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create tracked page: {str(e)}"  # More descriptive error
        )

@router.get("/{page_id}", response_model=TrackedPageOut)
async def get_tracked_page(page_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TrackedPage).where(TrackedPage.id == page_id, TrackedPage.is_deleted == False)
    )
    page = result.scalar_one_or_none()
    if not page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    return page

@router.put("/{page_id}", response_model=TrackedPageOut)
async def update_tracked_page(page_id: int, page: TrackedPageUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TrackedPage).where(TrackedPage.id == page_id, TrackedPage.is_deleted == False)
    )
    db_page = result.scalar_one_or_none()
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    if page.tenant_id is not None:
        db_page.tenant_id = page.tenant_id
    if page.main_url is not None:
        db_page.main_url = page.main_url
    if page.language is not None:
        db_page.language = page.language_value
    if page.page_type is not None:
        db_page.page_type = page.page_type_value
    if page.status is not None:
        db_page.status = page.status_value
    if page.kpi_data is not None:
        db_page.kpi_data = page.kpi_data
    if page.brief_id is not None:
        db_page.brief_id = page.brief_id
    if page.title is not None:
        db_page.title = page.title
    if page.description is not None:
        db_page.description = page.description
    
    await db.commit()
    await db.refresh(db_page)
    return db_page

@router.delete("/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tracked_page(page_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(TrackedPage).where(TrackedPage.id == page_id, TrackedPage.is_deleted == False)
    )
    db_page = result.scalar_one_or_none()
    if not db_page:
        raise HTTPException(status_code=404, detail="Tracked page not found")
    
    db_page.is_deleted = True
    await db.commit()
    return

@router.post("/tracked_pages/{page_id}/snapshots", response_model=PageSnapshotOut, status_code=status.HTTP_201_CREATED)
def create_page_snapshot(page_id: int, snapshot: PageSnapshotCreate, db: AsyncSession = Depends(get_db)):
    # This endpoint is not provided in the original file or the new code block
    # It's assumed to exist as it's called in the original file
    pass
