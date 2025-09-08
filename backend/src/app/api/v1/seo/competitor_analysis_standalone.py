"""CompetitorAnalysis standalone API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.core.worker.utils import (
    get_analysis_processing_status,
    process_analysis_document,
)
from src.app.crud import crud_competitor_analyses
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
        ca = await crud_competitor_analyses.create_with_user(
            db, obj_in=competitor_analysis_data, user_id=current_user.id
        )
        return CompetitorAnalysisResponse.model_validate(ca)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating CompetitorAnalysis: {str(e)}",
        )


@router.get("/{competitor_analysis_id}", response_model=CompetitorAnalysisResponse)
async def get_competitor_analysis(
    competitor_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CompetitorAnalysisResponse:
    """Get a CompetitorAnalysis document by ID."""
    ca = await crud_competitor_analyses.get(db, competitor_analysis_id)
    if not ca:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="CompetitorAnalysis not found"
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
        ca = await crud_competitor_analyses.update_by_id_with_user(
            db, id=competitor_analysis_id, obj_in=update_data, user_id=current_user.id
        )
        if not ca:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CompetitorAnalysis not found",
            )
        return CompetitorAnalysisResponse.model_validate(ca)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating CompetitorAnalysis: {str(e)}",
        )


@router.post("/{competitor_analysis_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_competitor_analysis(
    competitor_analysis_id: int,
    force: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Start processing a CompetitorAnalysis document."""
    return await process_analysis_document(
        document_id=competitor_analysis_id,
        document_type="CompetitorAnalysis",
        task_name="process_competitor_analysis_with_graph",
        force=force,
        get_document_func=crud_competitor_analyses.get,
        db=db,
    )


@router.get(
    "/{competitor_analysis_id}/processing-status", response_model=dict[str, object]
)
async def get_competitor_analysis_processing_status(
    competitor_analysis_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Get processing status for a CompetitorAnalysis document from Redis."""
    return await get_analysis_processing_status(
        document_id=competitor_analysis_id,
        document_type="competitor_analysis",
        context_prefix="competitor_analysis",
        get_document_func=crud_competitor_analyses.get,
        request=request,
        db=db,
    )


@router.delete("/{competitor_analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_competitor_analysis(
    competitor_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a CompetitorAnalysis document."""
    try:
        deleted = await crud_competitor_analyses.soft_delete_with_user(
            db, id=competitor_analysis_id, user_id=current_user.id
        )
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CompetitorAnalysis not found",
            )
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting CompetitorAnalysis: {str(e)}",
        )
