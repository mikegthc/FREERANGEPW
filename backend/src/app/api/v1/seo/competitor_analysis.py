from fastapi import APIRouter, Depends, HTTPException
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.crud.competitor_analysis import get_competitor_analysis
from src.app.schemas.competitor_analysis import CompetitorAnalysisInBrief

router = APIRouter(tags=["competitors"])


@router.get(
    "/{document_id}/competitor_analysis", response_model=CompetitorAnalysisInBrief
)
async def competitor_analysis_endpoint(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(
        get_current_user
    ),  # For authentication, but not using the user object
) -> CompetitorAnalysisInBrief:
    """Get competitor analysis for a document.

    Args:
        document_id: ID of the document/brief
        db: Database session dependency
        _: Current authenticated user (not used but required for auth)

    Returns:
        CompetitorAnalysisResponse: Response with competitor analysis data
    """
    try:
        return await get_competitor_analysis(document_id, db)
    except HTTPException as he:
        # Re-raise HTTP exceptions
        raise he
    except Exception as e:
        # Handle unexpected errors
        logger.error(f"Error in competitor_analysis_endpoint: {str(e)}")
        raise HTTPException(status_code=500)
