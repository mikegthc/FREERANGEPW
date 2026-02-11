"""CompetitorAnalysis standalone API endpoints."""

from typing import Any

from arq import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession
from traitlets import observe

from src.app.api.dependencies import get_arq_redis_pool, get_current_user
from src.app.core.db.database import get_db
from src.app.core.utils.task_helpers import execute_task_with_progress
from src.app.core.worker.tasks.serp_tasks import (
    persist_competitors,
    serp_api_search_on_demand,
)
from src.app.core.worker.utils import (
    get_analysis_processing_status,
    get_deterministic_job_id,
    get_job_status_safely,
    process_analysis_document,
)
from src.app.crud import (
    crud_competitor_analyses,
    crud_serp_entries,
    crud_serp_queries,
)
from src.app.crud.competitor_analysis import (
    get_competitor_analysis as get_competitor_analysis_service,
)
from src.app.models.user import User
from src.app.schemas.competitor_analysis import (
    CompetitorAnalysisCreate,
    CompetitorAnalysisResponse,
    CompetitorAnalysisUpdate,
)
from src.app.schemas.seo import BriefCompetitorAnalysis
from src.app.schemas.serp import SerpEntryListResponse, SerpEntryResponse

router = APIRouter(tags=["competitor-analyses"])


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


@router.get("/{competitor_analysis_id}/serp")
async def search_serp_results(
    competitor_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> SerpEntryListResponse:
    """Get SERP results for a KeywordAnalysis document."""
    ca = await crud_competitor_analyses.get(db, competitor_analysis_id)
    if not ca:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="CompetitorAnalysis not found"
        )

    try:
        serp_api_search_job_id = get_deterministic_job_id(
            "serp_api_search_on_demand",
            competitor_analysis_id,
            "manual_search",
        )
        job_status = await get_job_status_safely(serp_api_search_job_id, arq_redis)
        if job_status not in ["queued", "in_progress"]:
            result = await execute_task_with_progress(
                redis=arq_redis,
                task_key=serp_api_search_job_id,
                task_name="serp_api_search_on_demand",
                document_id=competitor_analysis_id,
                task_function=serp_api_search_on_demand,
                function_args=[
                    {"redis": arq_redis},
                    competitor_analysis_id,
                ],
                timeout=600,
                progress_update_interval=5,
                should_update_metadata=True,
            )
        if result["status"] == "error":
            raise HTTPException(status_code=500, detail=result["message"])
    except Exception as e:
        logger.error(
            f"Error executing SERP search for CompetitorAnalysis {competitor_analysis_id}: {str(e)}"
        )
        raise HTTPException(status_code=500)

    serp_data = await crud_serp_queries.get_latest_entries_by_document(
        db, document_id=competitor_analysis_id
    )
    return SerpEntryListResponse(
        items=[SerpEntryResponse.model_validate(item) for item in serp_data],
        total=len(serp_data),
        page=1,
        size=len(serp_data),
        pages=1,
    )


@router.post("/{competitor_analysis_id}/select_competitors")
async def select_competitors_for_competitor_analysis(
    competitor_analysis_id: int,
    serp_entry_ids: list[int],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Select competitors for a CompetitorAnalysis document."""
    ca = await crud_competitor_analyses.get(db, competitor_analysis_id)
    if not ca:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="CompetitorAnalysis not found"
        )

    # Here you would implement the logic to associate the selected SERP entries
    # with the CompetitorAnalysis document. This is a placeholder implementation.
    serp_results = await crud_serp_entries.get_multi_by_ids(db, ids=serp_entry_ids)

    try:
        competitor_ids = await persist_competitors(
            db,
            ca,
            [
                {"link": entry.url, "title": entry.title, "snippet": entry.snippet}
                for entry in serp_results
            ],
            tracked_page_position=None,
            has_tracked_page=False,
        )
        await db.commit()
        return {
            "message": f"Selected {len(competitor_ids)} competitors.",
            "competitor_ids": competitor_ids,
        }
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error selecting competitors: {str(e)}",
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


@router.get(
    "/{competitor_analysis_id}/competitor_analysis",
    response_model=BriefCompetitorAnalysis,
)
async def get_document_competitor_analysis(
    competitor_analysis_id: int, db: AsyncSession = Depends(get_db)
) -> BriefCompetitorAnalysis:
    """Get competitor analysis data of a brief."""
    ca = await crud_competitor_analyses.get(db, competitor_analysis_id)
    if not ca:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="CompetitorAnalysis not found"
        )

    # Use the new service function to get competitor analysis data
    competitor_analysis = await get_competitor_analysis_service(
        competitor_analysis_id, db
    )

    # logger.debug(domestic_analysis)
    # Convert Competitor objects to dictionaries
    competitors_dict = []
    for competitor in competitor_analysis.competitors[:10]:
        # Use model_dump() to convert Pydantic model to dict
        if hasattr(competitor, "model_dump"):
            competitor_dict = competitor.model_dump()
        # Fallback for older Pydantic versions or if it's already a dict
        elif hasattr(competitor, "dict"):
            competitor_dict = competitor.dict()
        else:
            competitor_dict = dict(competitor)

        competitors_dict.append(competitor_dict)

    # Convert from CompetitorAnalysisResponse to BriefCompetitorAnalysis
    return BriefCompetitorAnalysis(
        section_text=competitor_analysis.section_text or "",
        display=competitor_analysis.display,
        competitors=competitors_dict,
        average_word_count=None,  # Not implemented yet
        common_topics=[],  # Not implemented yet
    )
