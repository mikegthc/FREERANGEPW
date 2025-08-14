"""KeywordAnalysis API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.core.worker.utils import get_analysis_processing_status, process_analysis_document
from src.app.crud import crud_keyword_analyses
from src.app.models.user import User
from src.app.schemas.keyword_analysis import (
    KeywordAnalysisCreate,
    KeywordAnalysisResponse,
    KeywordAnalysisUpdate,
)

router = APIRouter(tags=["keyword-analysis"])


@router.post(
    "",
    response_model=KeywordAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_keyword_analysis(
    keyword_analysis_data: KeywordAnalysisCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Create a new KeywordAnalysis document."""
    try:
        ka = await crud_keyword_analyses.create_with_user(
            db, obj_in=keyword_analysis_data, user_id=current_user.id
        )
        return KeywordAnalysisResponse.model_validate(ka)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error creating KeywordAnalysis: {str(e)}",
        )


@router.get("/{keyword_analysis_id}", response_model=KeywordAnalysisResponse)
async def get_keyword_analysis(
    keyword_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Get a KeywordAnalysis document by ID."""
    ka = await crud_keyword_analyses.get(db, keyword_analysis_id)
    if not ka:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found")
    return KeywordAnalysisResponse.model_validate(ka)


@router.put("/{keyword_analysis_id}", response_model=KeywordAnalysisResponse)
async def update_keyword_analysis(
    keyword_analysis_id: int,
    update_data: KeywordAnalysisUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordAnalysisResponse:
    """Update a KeywordAnalysis document."""
    try:
        ka = await crud_keyword_analyses.update_by_id_with_user(
            db, id=keyword_analysis_id, obj_in=update_data, user_id=current_user.id
        )
        if not ka:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found")
        return KeywordAnalysisResponse.model_validate(ka)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating KeywordAnalysis: {str(e)}",
        )


@router.post("/{keyword_analysis_id}/process", status_code=status.HTTP_202_ACCEPTED)
async def process_keyword_analysis(
    keyword_analysis_id: int,
    force: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Start processing a KeywordAnalysis document."""
    return await process_analysis_document(
        document_id=keyword_analysis_id,
        document_type="KeywordAnalysis",
        task_name="process_keyword_analysis_with_graph",
        force=force,
        get_document_func=crud_keyword_analyses.get,
        db=db,
    )


@router.get("/{keyword_analysis_id}/processing-status", response_model=dict[str, object])
async def get_keyword_analysis_processing_status(
    keyword_analysis_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, object]:
    """Get processing status for a KeywordAnalysis document from Redis."""
    return await get_analysis_processing_status(
        document_id=keyword_analysis_id,
        document_type="keyword_analysis",
        context_prefix="keyword_analysis",
        get_document_func=crud_keyword_analyses.get,
        request=request,
        db=db,
    )

@router.delete("/{keyword_analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword_analysis(
    keyword_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a KeywordAnalysis document."""
    try:
        deleted = await crud_keyword_analyses.soft_delete_with_user(
            db, id=keyword_analysis_id, user_id=current_user.id
        )
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found")
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting KeywordAnalysis: {str(e)}",
        )