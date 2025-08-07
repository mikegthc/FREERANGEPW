"""CompetitorAnalysis standalone API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.utils import queue_task
from src.app.models.seo import CompetitorAnalysis
from src.app.models.user import User
from src.app.schemas.competitor_analysis import (
    CompetitorAnalysisCreate,
    CompetitorAnalysisResponse,
    CompetitorAnalysisUpdate,
)

router = APIRouter(tags=["competitor-analysis"])


@router.post(
    "",
    response_model=CompetitorAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_competitor_analysis(
    competitor_analysis_data: CompetitorAnalysisCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CompetitorAnalysisResponse:
    """Create a new CompetitorAnalysis document."""
    try:
        async with optimized_transaction_pattern(db) as session:
            # Create CompetitorAnalysis document
            ca = CompetitorAnalysis(
                tenant_id=competitor_analysis_data.tenant_id,
                title=competitor_analysis_data.title,
                description=competitor_analysis_data.description,
                focus_keyword=competitor_analysis_data.focus_keyword,
                status="draft",
                created_by_id=current_user.id,
                analysis_metadata=competitor_analysis_data.analysis_metadata or {},
            )
            
            session.add(ca)
            await session.flush()  # Get the ID
            await session.commit()
            
            # Refresh to get all fields
            await session.refresh(ca)
            
            return CompetitorAnalysisResponse.model_validate(ca)
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating CompetitorAnalysis: {str(e)}"
        )


@router.get("/{competitor_analysis_id}", response_model=CompetitorAnalysisResponse)
async def get_competitor_analysis(
    competitor_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CompetitorAnalysisResponse:
    """Get a CompetitorAnalysis document by ID."""
    async with optimized_transaction_pattern(db) as session:
        result = await session.execute(
            select(CompetitorAnalysis).where(
                CompetitorAnalysis.id == competitor_analysis_id,
                CompetitorAnalysis.is_deleted.is_(False)
            )
        )
        ca = result.scalar_one_or_none()
        
        if not ca:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CompetitorAnalysis not found"
            )
            
        return CompetitorAnalysisResponse.model_validate(ca)


@router.put("/{competitor_analysis_id}", response_model=CompetitorAnalysisResponse)
async def update_competitor_analysis(
    competitor_analysis_id: int,
    update_data: CompetitorAnalysisUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CompetitorAnalysisResponse:
    """Update a CompetitorAnalysis document."""
    try:
        async with optimized_transaction_pattern(db) as session:
            result = await session.execute(
                select(CompetitorAnalysis).where(
                    CompetitorAnalysis.id == competitor_analysis_id,
                    CompetitorAnalysis.is_deleted.is_(False)
                )
            )
            ca = result.scalar_one_or_none()
            
            if not ca:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="CompetitorAnalysis not found"
                )
            
            # Update fields
            update_dict = update_data.model_dump(exclude_unset=True)
            for field, value in update_dict.items():
                setattr(ca, field, value)
            
            ca.updated_by_id = current_user.id
            await session.commit()
            await session.refresh(ca)
            
            return CompetitorAnalysisResponse.model_validate(ca)
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating CompetitorAnalysis: {str(e)}"
        )


@router.post("/{competitor_analysis_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_competitor_analysis(
    competitor_analysis_id: int,
    force: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Start processing a CompetitorAnalysis document."""
    # Verify the CompetitorAnalysis exists
    async with optimized_transaction_pattern(db) as session:
        result = await session.execute(
            select(CompetitorAnalysis).where(
                CompetitorAnalysis.id == competitor_analysis_id,
                CompetitorAnalysis.is_deleted.is_(False)
            )
        )
        ca = result.scalar_one_or_none()
        
        if not ca:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CompetitorAnalysis not found"
            )
    
    try:
        # Queue the processing task
        job_id = await queue_task(
            task_name="process_competitor_analysis_with_graph",
            task_args=[competitor_analysis_id, force],
            priority=1,
        )
        
        return {
            "message": f"CompetitorAnalysis {competitor_analysis_id} processing started",
            "job_id": str(job_id),
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error starting CompetitorAnalysis processing: {str(e)}"
        )


@router.delete("/{competitor_analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_competitor_analysis(
    competitor_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a CompetitorAnalysis document."""
    try:
        async with optimized_transaction_pattern(db) as session:
            result = await session.execute(
                select(CompetitorAnalysis).where(
                    CompetitorAnalysis.id == competitor_analysis_id,
                    CompetitorAnalysis.is_deleted.is_(False)
                )
            )
            ca = result.scalar_one_or_none()
            
            if not ca:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="CompetitorAnalysis not found"
                )
            
            ca.is_deleted = True
            ca.updated_by_id = current_user.id
            await session.commit()
            
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting CompetitorAnalysis: {str(e)}"
        )