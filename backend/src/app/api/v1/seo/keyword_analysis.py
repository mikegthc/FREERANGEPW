"""KeywordAnalysis API endpoints."""

from typing import Any

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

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
    crud_brief_keyword,
    crud_keyword_analyses,
    crud_serp_entries,
    crud_serp_queries,
)
from src.app.models.user import User
from src.app.schemas.keyword_analysis import (
    KeywordAnalysisCreate,
    KeywordAnalysisResponse,
    KeywordAnalysisUpdate,
)
from src.app.schemas.seo import BriefKeywordAnalysis
from src.app.schemas.serp import SerpEntryListResponse, SerpEntryResponse
from src.app.services.keyword_analysis import get_keyword_analysis_base

router = APIRouter(tags=["keyword-analyses"])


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
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found"
        )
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
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="KeywordAnalysis not found",
            )
        return KeywordAnalysisResponse.model_validate(ka)
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating KeywordAnalysis: {str(e)}",
        )


@router.get(
    "/{keyword_analysis_id}/keyword_analysis", response_model=BriefKeywordAnalysis
)
async def get_document_keyword_analysis(
    keyword_analysis_id: int, db: AsyncSession = Depends(get_db)
) -> BriefKeywordAnalysis:
    if (
        keyword_analysis := await crud_keyword_analyses.get(db, id=keyword_analysis_id)
    ) is None:
        raise HTTPException(status_code=404, detail="KeywordAnalysis not found")
    base = await get_keyword_analysis_base(keyword_analysis, db)

    # existing behaviour for keywords
    brief_keywords = await crud_brief_keyword.get_by_brief_for_frontend(
        db,
        document_id=keyword_analysis_id,
        domestic_available=False,
        skip=0,
        limit=None,
    )
    if not brief_keywords:
        logger.warning(f"No brief keywords found for brief {keyword_analysis_id}")

    return BriefKeywordAnalysis(
        section_text=base.section_text,
        display=base.display,
        keyword_number_1=base.keyword_number_1,
        keyword_suggestions={
            "competitors": base.competitors,
            "data": brief_keywords,
        },
        keyword_placement_suggestions=base.keyword_placement_suggestions,
    )


@router.get("/{keyword_analysis_id}/serp")
async def search_serp_results(
    keyword_analysis_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> SerpEntryListResponse:
    """Get SERP results for a KeywordAnalysis document."""
    ka = await crud_keyword_analyses.get(db, keyword_analysis_id)
    if not ka:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found"
        )

    try:
        serp_api_search_job_id = get_deterministic_job_id(
            "serp_api_search_on_demand",
            keyword_analysis_id,
            "manual_search",
        )
        job_status = await get_job_status_safely(serp_api_search_job_id, arq_redis)
        if job_status not in ["queued", "in_progress"]:
            result = await execute_task_with_progress(
                redis=arq_redis,
                task_key=serp_api_search_job_id,
                task_name="serp_api_search_on_demand",
                document_id=keyword_analysis_id,
                task_function=serp_api_search_on_demand,
                function_args=[
                    {"redis": arq_redis},
                    keyword_analysis_id,
                ],
                timeout=600,
                progress_update_interval=5,
                should_update_metadata=True,
            )
        if result["status"] == "error":
            raise HTTPException(status_code=500, detail=result["message"])
    except Exception as e:
        logger.error(
            f"Error executing SERP search for KeywordAnalysis {keyword_analysis_id}: {str(e)}"
        )
        raise HTTPException(status_code=500)

    serp_data = await crud_serp_queries.get_latest_entries_by_document(
        db, document_id=keyword_analysis_id
    )
    return SerpEntryListResponse(
        items=[SerpEntryResponse.model_validate(item) for item in serp_data],
        total=len(serp_data),
        page=1,
        size=len(serp_data),
        pages=1,
    )


@router.post("/{keyword_analysis_id}/select_competitors")
async def select_competitors_for_keyword_analysis(
    keyword_analysis_id: int,
    serp_entry_ids: list[int],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Select competitors for a KeywordAnalysis document."""
    ka = await crud_keyword_analyses.get(db, keyword_analysis_id)
    if not ka:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="KeywordAnalysis not found"
        )

    # Here you would implement the logic to associate the selected SERP entries
    # with the KeywordAnalysis document. This is a placeholder implementation.
    serp_results = await crud_serp_entries.get_multi_by_ids(db, ids=serp_entry_ids)

    try:
        competitor_ids = await persist_competitors(
            db,
            ka,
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


@router.get(
    "/{keyword_analysis_id}/processing-status", response_model=dict[str, object]
)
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
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="KeywordAnalysis not found",
            )
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error deleting KeywordAnalysis: {str(e)}",
        )
