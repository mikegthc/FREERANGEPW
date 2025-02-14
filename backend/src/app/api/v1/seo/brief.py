from fastapi import APIRouter, Depends, HTTPException, status, Request, BackgroundTasks
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.app.core.db.database import get_db
from src.app.models.seo import Brief
from src.app.schemas.brief import BriefCreate, BriefResponse, BriefUpdate
from src.app.api.dependencies import get_current_user
from src.app.models.user import User
from src.app.crud.brief import BriefCRUD
import logging
from datetime import datetime, UTC

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Briefs"])

brief_crud = BriefCRUD(Brief)

@router.get("", response_model=List[BriefResponse])
async def get_briefs(db: AsyncSession = Depends(get_db)):
    """Get all briefs."""
    stmt = select(Brief).where(Brief.is_deleted == False)
    result = await db.execute(stmt)
    return result.scalars().all()

@router.get("/{brief_id}", response_model=BriefResponse)
async def get_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get a brief by ID."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief

@router.post("", response_model=BriefResponse, status_code=status.HTTP_201_CREATED)
async def create_brief(
    brief: BriefCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new brief."""
    new_brief = await brief_crud.create_with_owner(
        db=db,
        obj_in=brief,
        owner_id=current_user.id
    )
    return new_brief

@router.put("/{brief_id}", response_model=BriefResponse)
async def update_brief(brief_id: int, brief: BriefUpdate, db: AsyncSession = Depends(get_db)):
    """Update a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    if brief.title is not None:
        db_brief.title = brief.title
    if brief.status is not None:
        db_brief.status = brief.status
    if brief.priority is not None:
        db_brief.priority = brief.priority
    if brief.due_date is not None:
        db_brief.due_date = brief.due_date
    if brief.brief_metadata is not None:
        db_brief.brief_metadata = brief.brief_metadata
    if brief.focus_keyword is not None:
        db_brief.focus_keyword = brief.focus_keyword
    
    await db.commit()
    await db.refresh(db_brief)
    return db_brief

@router.delete("/{brief_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    db_brief.is_deleted = True
    await db.commit()
    return

@router.post("/{brief_id}/process", response_model=BriefResponse)
async def process_brief(
    brief_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Process a brief by triggering the content analysis pipeline:
    1. SERP Analysis - Find competitor pages
    2. Content Scraping - Get competitor content
    3. Content Analysis - Analyze competitor content
    4. Keyword Analysis - Extract and analyze keywords
    5. SEO Recommendations - Generate optimization suggestions
    
    Args:
        brief_id: ID of the Brief to process
        request: FastAPI request object
        background_tasks: FastAPI background tasks
        db: Database session
        current_user: Current authenticated user

    Returns:
        BriefResponse with status message

    Raises:
        HTTPException: If brief not found or user doesn't have permission
    """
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
            "process_brief",
            brief_id,
            _job_id=f"brief_process_{brief_id}_{int(datetime.now(UTC).timestamp())}"
        )

        # Update brief status
        brief.status = "processing"
        brief.last_processed_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(brief)

        return brief

    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing brief: {str(e)}"
        )
