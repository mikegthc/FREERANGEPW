"""KeywordAnalysis API endpoints."""

import logging
from datetime import UTC, datetime

from arq.connections import ArqRedis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_arq_redis_pool, get_current_user
from src.app.core.db.database import get_db
from src.app.core.worker.utils import (
    get_analysis_processing_status,
    process_analysis_document,
)
from src.app.crud import crud_keyword_analyses
from src.app.models.user import User
from src.app.schemas.keyword_analysis import (
    CompetitorSelectionResponse,
    KeywordAnalysisCreate,
    KeywordAnalysisResponse,
    KeywordAnalysisUpdate,
    ProcessWithCompetitorsRequest,
)

router = APIRouter(tags=["keyword-analysis"])
logger = logging.getLogger(__name__)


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


@router.put("/{keyword_analysis_id}/processWithCompetitors")
async def process_keyword_analysis_with_competitors(
    keyword_analysis_id: int,
    request_data: ProcessWithCompetitorsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> CompetitorSelectionResponse | dict[str, str]:
    """Process keyword analysis with competitor selection (similar to addKeywords flow).

    If selected_competitor_ids is None/empty:
        - Fetch SERP results and return competitor list for selection
    If selected_competitor_ids is provided:
        - Use selected competitors and start processing
        - Return processing status
    """
    try:
        # Get keyword analysis document
        ka = await crud_keyword_analyses.get(db, keyword_analysis_id)
        if not ka:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="KeywordAnalysis not found",
            )

        if not ka.focus_keyword:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Focus keyword is required",
            )

        # If no competitors selected, fetch and return competitor list
        if not request_data.selected_competitor_ids:
            logger.info(
                f"Fetching competitors for keyword analysis {keyword_analysis_id}"
            )

            # Run SERP search to get competitors
            from src.app.services.serp_service import SerpApiRequest, SerpService
            from src.app.utils import extract_domain

            # Use KeywordAnalysis country/language fields or defaults
            country = ka.country.value if ka.country else "us"  # Default to US
            language = ka.language.value if ka.language else "en"  # Default to English

            # Create SERP request
            serp_request = SerpApiRequest(
                query=ka.focus_keyword,
                gl=country,
                hl=language,
                google_domain=SerpApiRequest.get_google_domain(country),
                location=SerpApiRequest.get_location(country),
            )

            # Get SERP results
            serp_service = SerpService(worker_ctx={})
            try:
                logger.info(
                    f"Fetching SERP results for keyword analysis {keyword_analysis_id} with query: {ka.focus_keyword}"
                )
                response = await serp_service.search(serp_request)
                await serp_service.close()

                if response.error:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"SERP API error: {response.error}",
                    )

                # Extract competitors from organic results
                competitors = []
                organic_results = response.organic_results

                for i, result in enumerate(
                    organic_results[:10], start=1
                ):  # Top 10 results
                    url = result.get("link", "")
                    domain = extract_domain(url) if url else ""

                    competitors.append(
                        {
                            "id": i,  # Temporary ID for selection
                            "url": url,
                            "domain": domain,
                            "title": result.get("title"),
                            "snippet": result.get("snippet"),
                            "rank": i,
                        }
                    )

                # Store SERP results in analysis_metadata for later use
                if not ka.analysis_metadata:
                    ka.analysis_metadata = {}

                ka.analysis_metadata["serp_search"] = {
                    "query": ka.focus_keyword,
                    "results": organic_results,
                    "fetched_at": datetime.now(UTC).isoformat(),
                }

                logger.info(
                    f"Stored SERP results for keyword analysis {keyword_analysis_id}"
                )
                await db.commit()

                return CompetitorSelectionResponse(
                    focus_keyword=ka.focus_keyword,
                    competitors=competitors,
                    total_found=len(competitors),
                )

            except Exception as e:
                await serp_service.close()
                logger.error(f"Error fetching SERP results: {str(e)}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Error fetching competitors: {str(e)}",
                )

        # If competitors are selected, process them and start analysis
        else:
            logger.info(
                f"Processing keyword analysis {keyword_analysis_id} with selected competitors"
            )

            # Get stored SERP results
            serp_results = (
                ka.analysis_metadata.get("serp_search", {}).get("results", [])
                if ka.analysis_metadata
                else []
            )

            if not serp_results:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No SERP results found. Please fetch competitors first by calling this endpoint without selected_competitor_ids.",
                )

            # Filter selected competitors
            from src.app.utils import extract_domain

            selected_competitors = []
            for competitor_id in request_data.selected_competitor_ids:
                if 1 <= competitor_id <= len(serp_results):
                    result = serp_results[competitor_id - 1]  # Convert to 0-based index
                    url = result.get("link", "")
                    domain = extract_domain(url) if url else ""

                    selected_competitors.append(
                        {
                            "id": competitor_id,
                            "url": url,
                            "domain": domain,
                            "title": result.get("title"),
                            "snippet": result.get("snippet"),
                            "rank": competitor_id,
                        }
                    )

            if not selected_competitors:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No valid competitors selected",
                )

            # Update analysis_metadata with selected competitors
            if not ka.analysis_metadata:
                ka.analysis_metadata = {}

            ka.analysis_metadata["selected_competitors"] = selected_competitors
            ka.analysis_metadata["competitor_selection_completed_at"] = datetime.now(
                UTC
            ).isoformat()

            logger.info(
                f"Selected {len(selected_competitors)} competitors for keyword analysis {keyword_analysis_id}"
            )

            # Clear full SERP results to save space, keep only selected ones
            ka.analysis_metadata["serp_search"]["results"] = [
                serp_results[i - 1] for i in request_data.selected_competitor_ids
            ]

            await db.commit()

            # Now start the processing (similar to addKeywords)
            return await process_analysis_document(
                document_id=keyword_analysis_id,
                document_type="KeywordAnalysis",
                task_name="process_keyword_analysis_with_graph",
                force=False,
                get_document_func=crud_keyword_analyses.get,
                db=db,
            )

    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        logger.error(f"Error in process_keyword_analysis_with_competitors: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}",
        )
