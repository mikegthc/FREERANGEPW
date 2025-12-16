import hashlib
import json
import time
import uuid
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from urllib.parse import urlparse

from arq import ArqRedis
from bs4 import BeautifulSoup, Tag
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi_limiter.depends import RateLimiter
from jinja2 import Template
from langfuse import get_client as get_langfuse_client
from langfuse import observe
from loguru import logger
from sqlalchemy import String, func, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.api.dependencies import (
    get_ai_service,
    get_arq_redis_pool,
    get_current_user,
    get_default_tenant,
)
from src.app.core.config import settings
from src.app.core.db.database import get_db
from src.app.core.utils.common import get_nested
from src.app.core.utils.select_querying import apply_filters_select
from src.app.core.utils.task_helpers import (
    execute_task_with_progress,
    update_brief_metadata,
)
from src.app.core.worker.tasks.graph_orchestrator import prepare_for_reprocessing
from src.app.core.worker.tasks.keyword_extraction_tasks import (
    KeywordScoringResult,
    KeywordScoringRow,
    compute_scores,
    populate_keyword_data,
    score_keywords,
)
from src.app.core.worker.utils import get_deterministic_job_id, get_job_status_safely
from src.app.crud.brief import crud_brief_competitors
from src.app.crud.brief import crud_briefs as crud_briefs_v2
from src.app.crud.competitor_analysis import get_competitor_analysis, get_competitors_by_document, get_snapshot_analysis
from src.app.crud.document import crud_document_resources
from src.app.crud.keyword import (
    crud_brief_keyword,
    crud_keyword,
    numerical_intent_to_letters,
)
from src.app.crud.seo import crud_briefs
from src.app.models.enums import (
    LanguageEnum,
)
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    BriefSection,
    Keyword,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    SectionTemplate,
    SnapshotHeading,
)
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User
from src.app.schemas.brief import BriefListResponse, BriefResponse
from src.app.schemas.document_resource import (
    DocumentResourceCreate,
    DocumentResourceUpdate,
)
from src.app.schemas.keyword import BatchKeywordCreate, BriefKeywordCreate, BriefKeywordUpdate, KeywordCreate
from src.app.schemas.seo import (
    BriefCompetitorAnalysis,
    BriefContentAnalysis,
    BriefCreateAPI,
    BriefCreateDB,
    BriefInDB,
    BriefKeywordAnalysis,
    BriefOverview,
    BriefPerformance,
    BriefSEOStructure,
    BriefUpdate,
    KeywordPlacementCreate,
    KeywordPlacementResponse,
    KeywordScoringPreviewRequest,
    SectionDisplayUpdate,
    SectionHeadingUpdate,
    SectionTextUpdate,
)
from src.app.services.ai_service import AIService

router = APIRouter(tags=["briefs"])


@router.get("", response_model=BriefListResponse)
async def get_briefs(
    request: Request,
    tenant_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    status: Literal["completed", "draft"] | None = None,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> BriefListResponse:
    base_q = select(Brief).outerjoin(User, Brief.created_by_id == User.id).where(Brief.is_deleted.is_(False))

    if not current_user.is_superuser:
        base_q = base_q.join(TenantUser, Brief.tenant_id == TenantUser.tenant_id).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    if tenant_id:
        base_q = base_q.where(Brief.tenant_id == tenant_id)

    if status is not None:
        base_q = base_q.where(Brief.status == status)

    if search:
        search = search.strip()
        if search:
            base_q = base_q.outerjoin(
                TrackedPage, TrackedPage.document_id == Brief.id
            ).where(
                sa_cast(Brief.id, String).like(f"{search}%")
                | Brief.title.ilike(f"%{search}%")
                | Brief.description.ilike(f"%{search}%")
                | Brief.focus_keyword.ilike(f"%{search}%")
                | TrackedPage.main_url.ilike(f"%{search}%")
            )

    base_q = apply_filters_select(
        base_q,
        Brief,
        request.query_params,
        reserved_keys={
            "order_by",
            "limit",
            "skip",
            "offset",
            "page",
            "size",
            "tenant_id",
            "search",
        },
    )

    total_stmt = base_q.with_only_columns(func.count()).order_by(None)
    total: int = (await db.scalar(total_stmt)) or 0

    list_stmt = base_q.order_by(Brief.created_at.desc()).offset(skip).limit(limit)

    items = [BriefResponse.model_validate(i) for i in (await db.execute(list_stmt)).scalars().all()]
    return BriefListResponse(items=items, skip=skip, limit=limit, total=total)


@router.post(
    "",
    response_model=BriefInDB,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RateLimiter(times=15, seconds=60))],
)
async def create_brief(
    brief: BriefCreateAPI, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> Brief:
    """Create a new brief for a tenant."""
    try:
        tenant_id = None

        if brief.tenant_id and current_user.is_superuser:
            # Superuser is allowed to create a brief for any tenant
            tenant_id = brief.tenant_id
        elif brief.tenant_id:
            # Verify if user is associated with the provided tenant
            stmt = (
                select(TenantUser)
                .where(
                    TenantUser.user_id == current_user.id,
                    TenantUser.tenant_id == brief.tenant_id,
                    TenantUser.is_deleted == False,
                )
                .limit(1)
            )  # to be sure: limit to 1
            result = await db.execute(stmt)
            tenant_user = result.scalar_one_or_none()
            tenant_id = tenant_user.tenant_id if tenant_user else None
        else:
            # Get the single associated tenant from user
            stmt = (
                select(TenantUser).where(TenantUser.user_id == current_user.id, TenantUser.is_deleted == False).limit(1)
            )  # to be sure: limit to 1
            result = await db.execute(stmt)
            tenant_user = result.scalar_one_or_none()
            tenant_id = tenant_user.tenant_id if tenant_user else None

        # Raise an error if user is not associated with any tenant
        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Tenant with id {tenant_id} not found or not associated with user!",
            )

        # Get the data without tenant_id
        brief_data = brief.model_dump(exclude={"tenant_id"})

        # Create internal brief object with required fields
        brief_db = BriefCreateDB(**brief_data, created_by_id=current_user.id, tenant_id=tenant_id)

        # Create the brief
        db_brief = await crud_briefs.create(db, obj_in=brief_db)
        logger.info(f"Created brief for tenant {tenant_id} with data: {db_brief}")
        return db_brief
    except Exception as e:
        logger.error(f"Error creating brief: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.get("/{brief_id}", response_model=BriefInDB)
async def get_brief(
    brief_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Brief:
    """Get a specific brief by ID."""
    result = await db.execute(select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False))
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief


@router.put("/{brief_id}", response_model=BriefInDB)
async def update_brief(
    brief_id: int,
    brief: BriefUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Brief:
    """Update a specific brief."""
    result = await db.execute(select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False))
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    try:
        updated_brief = await crud_briefs.update(db, db_obj=db_brief, obj_in=brief)
        return updated_brief
    except Exception as e:
        logger.error(f"Error updating brief {brief_id}: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.delete("/{brief_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brief(
    brief_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a brief."""
    result = await db.execute(select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False))
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    db_brief.is_deleted = True
    await db.commit()
    return


@router.post("/{brief_id}/process", response_model=BriefInDB)
async def process_brief(
    brief_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    force: bool = False,  # Add force parameter with default False
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Brief:
    """
    Process a brief by triggering the content analysis pipeline:
    1. SERP Analysis - Find competitor pages
    2. Content Scraping - Get competitor content
    3. Content Analysis - Analyze competitor content
    4. Keyword Analysis - Extract and analyze keywords
    5. SEO Recommendations - Generate optimization suggestions

    This endpoint uses graph-based orchestration for improved reliability
    and performance through parallel execution and optimized database transactions.

    Args:
        brief_id: ID of the Brief to process
        request: FastAPI request object
        background_tasks: FastAPI background tasks
        force: If True, override existing job detection and start a new job regardless
        db: Database session
        current_user: Current authenticated user

    Returns:
        BriefInDB with status message

    Raises:
        HTTPException: If brief not found or user doesn't have permission
    """
    try:
        # Verify brief exists and user has access
        brief = await crud_briefs.get(db=db, id=brief_id)
        if not brief:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Brief {brief_id} not found")

        # Check if user has access to this brief
        if not current_user.is_superuser and brief.tenant_id not in [t.id for t in current_user.tenants]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions to process this brief"
            )

        # Clear previous job results before reprocessing
        redis = request.app.state.arq_redis
        cleared_jobs = await prepare_for_reprocessing(redis, brief_id)
        logger.info(f"Cleared {cleared_jobs} previous job results for brief {brief_id}")

        # Set processing status and started_at timestamp
        brief.status = "processing"
        brief.started_at = datetime.now(UTC)
        brief.completed_at = None  # Reset completed_at in case of reprocessing

        # Update brief metadata
        brief.analysis_metadata = {
            **(brief.analysis_metadata or {}),
            "processing_type": "graph-based",
            "processing_started_at": datetime.now(UTC).isoformat(),
        }

        await db.commit()
        await db.refresh(brief)

        # Use the graph-based approach
        task_name = "process_brief_with_graph"

        # Create a deterministic job ID
        job_id = get_deterministic_job_id("brief_graph", brief_id)

        # If force is True, we need to delete any existing job first
        if force:
            # Check if job exists
            job_exists = await redis.exists(f"arq:job:{job_id}")
            result_exists = await redis.exists(f"arq:result:{job_id}")

            if job_exists or result_exists:
                logger.info(f"Force parameter used - removing existing job {job_id} for brief {brief_id}")

                # Try to cancel the job if it's still running
                if job_exists:
                    try:
                        await redis.delete(f"arq:job:{job_id}")
                    except Exception as e:
                        logger.warning(f"Error deleting job {job_id}: {str(e)}")

                # Delete the result
                if result_exists:
                    try:
                        await redis.delete(f"arq:result:{job_id}")
                    except Exception as e:
                        logger.warning(f"Error deleting job result {job_id}: {str(e)}")

        # Start the processing pipeline
        job = await redis.enqueue_job(
            task_name,
            brief_id,
            force=force,  # Pass force parameter
            _queue_name="arq:queue",
            _job_id=job_id,
        )

        if job is None and not force:
            logger.info(f"Brief {brief_id} is already being processed with job ID {job_id}")
        elif job is None and force:
            # This shouldn't happen after deleting the existing job, but handle it just in case
            logger.warning(f"Force parameter used but couldn't create new job for brief {brief_id}")
            # Try once more with a unique job ID as a fallback
            fallback_job_id = f"{job_id}_{uuid.uuid4().hex[:8]}"
            job = await redis.enqueue_job(
                task_name,
                brief_id,
                force=force,  # Pass force parameter to fallback job too
                _queue_name="arq:queue",
                _job_id=fallback_job_id,
            )
            if job is not None:
                logger.info(f"Successfully created fallback job {fallback_job_id} for brief {brief_id}")
            else:
                logger.error(f"Failed to create fallback job for brief {brief_id}")
        else:
            if force:
                logger.info(f"Force reprocessing started for brief {brief_id} with job ID {job_id}")
            else:
                logger.info(f"Started graph-based processing for brief {brief_id} with job ID {job_id}")

        return brief

    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error processing brief")


@router.get("/{brief_id}/metadata", response_model=dict[str, Any])
async def get_brief_metadata(brief_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Get metadata for a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    metadata = brief.analysis_metadata or {}
    metadata["default_keyword_scoring_weights"] = settings.KEYWORD_SCORING_WEIGHTS
    return metadata


@router.put("/{brief_id}/metadata", response_model=dict[str, Any])
async def update_brief_metadata_endpoint(
    brief_id: int,
    metadata: dict[str, Any],
    db: AsyncSession = Depends(get_db),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> dict[str, Any]:
    """Update metadata for a brief."""
    success = await update_brief_metadata(brief_id, metadata, arq_redis)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to update brief metadata")
    if "keyword_scoring_weights" in metadata:
        scoring_job_id = get_deterministic_job_id("score_keywords", brief_id)
        job_status = await get_job_status_safely(scoring_job_id, arq_redis)
        if job_status not in ["queued", "in_progress"]:
            await execute_task_with_progress(
                redis=arq_redis,
                task_key=scoring_job_id,
                task_name="score_keywords",
                document_id=brief_id,
                task_function=score_keywords,
                function_args=[{"redis": arq_redis}, brief_id, True],
                timeout=600,
                progress_update_interval=5,
                should_update_metadata=True,
                completion_metadata={"keyword_scoring_weights": metadata["keyword_scoring_weights"]},
            )
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief.analysis_metadata or {}


@router.get("/{brief_id}/overview", response_model=BriefOverview)
async def get_brief_overview(brief_id: int, db: AsyncSession = Depends(get_db)) -> BriefOverview:
    """Get overview section of a brief."""
    # Query brief with tracked_pages relationship loaded
    stmt_b = (
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False).options(selectinload(Brief.tracked_pages))
    )
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get section data
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == "overview")
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    # Get the latest performance metrics for the brief's tracked pages
    ranking = 0
    tracked_page = None
    page_url = ""
    page_type = ""

    if brief.tracked_pages:
        # Get the first tracked page (assuming one brief is associated with one primary page)
        tracked_page = brief.tracked_pages[0] if brief.tracked_pages else None
        tracked_page_id = tracked_page.id if tracked_page else None

        # Get the URL from tracked page
        if tracked_page:
            page_url = tracked_page.main_url
            page_type = tracked_page.page_type.value if tracked_page.page_type else ""

        if tracked_page_id:
            # Query for the latest performance metrics
            stmt_pm = (
                select(PerformanceMetrics)
                .where(PerformanceMetrics.tracked_page_id == tracked_page_id)
                .order_by(PerformanceMetrics.date.desc())
                .limit(1)
            )

            result_pm = await db.execute(stmt_pm)
            latest_metrics = result_pm.scalar_one_or_none()

            if latest_metrics:
                ranking = int(latest_metrics.position)  # Convert position to ranking

    # If no URL from tracked page, try to get it from brief metadata
    if not page_url and brief.analysis_metadata and "url" in brief.analysis_metadata:
        page_url = brief.analysis_metadata.get("url", "")

    # If no page type from tracked page, try to get it from brief metadata
    if (
        not page_type
        and brief.analysis_metadata
        and "page_type" in brief.analysis_metadata
    ):
        page_type = brief.analysis_metadata.get("page_type", "")

    # If no section exists, create one with default text from template
    if not section:
        # Get template for brief's language
        template_query = select(SectionTemplate).where(
            SectionTemplate.language == brief.language,
            SectionTemplate.section_type == "overview",
            SectionTemplate.is_deleted == False,
        )
        template_result = await db.execute(template_query)
        template = template_result.scalar_one_or_none()

        # Process template content or use fallback
        if template:
            content = template.default_text
            # Replace placeholders with brief data
            if "{{focus_keyword}}" in content:
                content = content.replace("{{focus_keyword}}", brief.focus_keyword or "")
            if "{{page_url}}" in content:
                content = content.replace("{{page_url}}", page_url or "")
            if "{{page_type}}" in content:
                content = content.replace("{{page_type}}", page_type or "")
            if "{{country}}" in content:
                content = content.replace("{{country}}", brief.country.value if brief.country else "")
            if "{{language}}" in content:
                content = content.replace("{{language}}", brief.language.value if brief.language else "")
            if "{{current_rank}}" in content:
                logger.debug("Setting rank in overview")
                # Check if we have tracked_page_rank in brief_metadata
                tracked_page_rank = None
                if brief.analysis_metadata:
                    tracked_page_rank = brief.analysis_metadata.get("tracked_page_rank")

                # if page rank is not found, go through saved competitors as an alternative
                if not tracked_page_rank:
                    logger.warning(f"Page Rank missing in brief metadata for brief {brief_id}.")
                    if (
                        competitors := await get_competitors_by_document(brief_id, db)
                    ) is not None:
                        for i, c in enumerate(competitors):
                            if c["url"] == page_url:
                                tracked_page_rank = i + 1
                                logger.warning(
                                    f"Found tracked page rank via fallback method of counting competitors for brief {brief_id}"
                                )
                                break
                # Use tracked_page_rank if available, otherwise use ranking or default to "N/A"
                rank_value = tracked_page_rank if tracked_page_rank is not None else (ranking or "N/A")
                content = content.replace("{{current_rank}}", str(rank_value))
        else:
            # fail by returning no template found error
            raise HTTPException(status_code=404, detail="No template found for this language")

        # Create and save the section
        section = BriefSection(
            document_id=brief_id,
            name="overview",
            content=content,
            display=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            template_id=template.id if template else None,
        )
        db.add(section)
        await db.commit()
        await db.refresh(section)
    else:
        # Update existing section with current data
        content = section.content

        # Replace placeholders with brief data
        if "{{focus_keyword}}" in content:
            content = content.replace("{{focus_keyword}}", brief.focus_keyword or "")
        if "{{page_url}}" in content:
            content = content.replace("{{page_url}}", page_url or "")
        if "{{page_type}}" in content:
            content = content.replace("{{page_type}}", page_type or "")
        if "{{country}}" in content:
            content = content.replace("{{country}}", brief.country.value if brief.country else "")
        if "{{language}}" in content:
            content = content.replace("{{language}}", brief.language.value if brief.language else "")
        if "{{current_rank}}" in content:
            logger.debug("Setting rank in overview")
            # Check if we have tracked_page_rank in brief_metadata
            tracked_page_rank = None
            if brief.analysis_metadata:
                tracked_page_rank = brief.analysis_metadata.get("tracked_page_rank")
            # if page rank is not found, go through saved competitors as an alternative
            if not tracked_page_rank:
                logger.warning(f"Page Rank missing in brief metadata for brief {brief_id}.")
                if (
                    competitors := await get_competitors_by_document(brief_id, db)
                ) is not None:
                    for i, c in enumerate(competitors):
                        if c["url"] == page_url:
                            tracked_page_rank = i + 1
                            logger.warning(
                                f"Found tracked page rank via fallback method of counting competitors for brief {brief_id}"
                            )
                        break
            # Use tracked_page_rank if available, otherwise use ranking or default to "N/A"
            rank_value = tracked_page_rank if tracked_page_rank is not None else (ranking or "N/A")
            content = content.replace("{{current_rank}}", str(rank_value))

        # Only update if content has changed
        if content != section.content:
            section.content = content
            section.updated_at = datetime.now(UTC)
            await db.commit()
            await db.refresh(section)

    return BriefOverview(
        section_text=section.content,
        display=section.display,
        title=brief.title or "",
        description=brief.description,
        status=brief.status,
        priority=brief.priority,
        focus_keyword=brief.focus_keyword or "",
        country=brief.country,
        language=brief.language,
        ranking=ranking,
        url=page_url,
        brief_metadata=brief.analysis_metadata or {},
    )


@router.get("/{brief_id}/performance", response_model=BriefPerformance)
async def get_brief_performance(brief_id: int, db: AsyncSession = Depends(get_db)) -> BriefPerformance:
    """Get performance metrics of a brief."""
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get section data
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == "performance")
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    # Get tracked page for this brief
    tracked_page_result = await db.execute(
        select(TrackedPage)
        .where(TrackedPage.document_id == brief_id)
        .where(TrackedPage.is_deleted == False)  # noqa: E712
        .limit(1)
    )
    tracked_page = tracked_page_result.scalar_one_or_none()

    # Default response with empty metrics
    performance_data: dict[str, Any] = {
        "section_text": section.content if section else "Performance metrics will be available after processing",
        "display": section.display if section else True,
        "metrics": [],
        "insights": "Performance insights will be available after processing",
        "ai_insights": None,
    }

    # If we have a tracked page, try to get performance metrics
    if tracked_page:
        # Get ALL performance metrics for this tracked page
        performance_result = await db.execute(
            select(PerformanceMetrics)
            .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
            .order_by(PerformanceMetrics.date.desc())
        )
        performance_metrics = performance_result.scalars().all()

        # Get the most recent record for insights
        latest_performance = performance_metrics[0] if performance_metrics else None

        # If we have performance data, update the response
        if performance_metrics:
            try:
                # Handle metrics parsing and normalization
                all_metrics_data = []
                unique_months = set()

                # Process each performance metric record
                for performance in performance_metrics:
                    raw_metrics = performance.metrics

                    # Handle string vs dict/list format
                    if isinstance(raw_metrics, str):
                        try:
                            raw_metrics = json.loads(raw_metrics)
                        except json.JSONDecodeError as e:
                            logger.error(f"Failed to parse metrics JSON string for brief {brief_id}: {str(e)}")
                            logger.debug(f"Raw metrics content: {raw_metrics[:100]}...")
                            raw_metrics = {}

                    # Now handle different formats of metrics data
                    if isinstance(raw_metrics, dict):
                        # If it's a single metric entry as a dict
                        normalized = normalize_metric(raw_metrics)
                        # Only add if we haven't seen this month before
                        if normalized["month"] not in unique_months:
                            all_metrics_data.append(normalized)
                            unique_months.add(normalized["month"])
                    elif isinstance(raw_metrics, list):
                        # If it's a list of metrics
                        for metric in raw_metrics:
                            normalized = normalize_metric(metric)
                            # Only add if we haven't seen this month before
                            if normalized["month"] not in unique_months:
                                all_metrics_data.append(normalized)
                                unique_months.add(normalized["month"])
                    else:
                        # Fallback for unknown format
                        logger.warning(f"Unknown metrics format for brief {brief_id}: {type(raw_metrics)}")

                performance_data["metrics"] = all_metrics_data

                # Get insights from the most recent performance record
                if latest_performance:
                    performance_data["insights"] = latest_performance.insights or "No insights available"

                    # Process AI insights
                    if latest_performance.ai_insights:
                        # Handle various formats of ai_insights
                        ai_insights = latest_performance.ai_insights

                        if isinstance(ai_insights, str):
                            performance_data["ai_insights"] = ai_insights
                        elif isinstance(ai_insights, dict):
                            # Try to get the summary if available
                            if ai_insights.get("summary"):
                                if isinstance(ai_insights["summary"], list):
                                    performance_data["ai_insights"] = "\n\n".join(ai_insights["summary"])
                                else:
                                    performance_data["ai_insights"] = str(ai_insights["summary"])
                            else:
                                # Try to stringify the whole object
                                try:
                                    performance_data["ai_insights"] = str(ai_insights)
                                except Exception as e:
                                    logger.error(f"Error converting AI insights to string: {str(e)}")
                                    performance_data["ai_insights"] = "AI insights available but could not be displayed"
                        else:
                            # Try to convert to string
                            try:
                                performance_data["ai_insights"] = str(ai_insights)
                            except Exception as e:
                                logger.error(f"Error converting AI insights to string: {str(e)}")

            except Exception as e:
                logger.error(f"Error processing performance data for brief {brief_id}: {str(e)}")
                logger.exception(e)  # Log the full stack trace

    return BriefPerformance(**performance_data)


def normalize_metric(metric: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a metric object to ensure it has all required fields in the correct format.

    Args:
        metric: A metric object that might be in different formats

    Returns:
        dict: A normalized metric object with all required fields
    """
    normalized = {"month": "Unknown", "clicks": 0, "impressions": 0, "ctr": "0%", "avg_positions": "0.0"}

    # Handle month field
    if "month" in metric and metric["month"]:
        normalized["month"] = str(metric["month"])
    elif "date" in metric and metric["date"]:
        try:
            # If it's a date string like YYYY-MM-DD, convert to Month YYYY
            if isinstance(metric["date"], str) and len(metric["date"]) >= 10:
                from datetime import datetime

                date_obj = datetime.strptime(metric["date"][:10], "%Y-%m-%d")
                normalized["month"] = date_obj.strftime("%B %Y")
            else:
                normalized["month"] = str(metric["date"])
        except Exception:
            # Keep default if conversion fails
            pass

    # Handle numeric fields
    if "clicks" in metric and metric["clicks"] is not None:
        try:
            normalized["clicks"] = int(metric["clicks"])
        except (ValueError, TypeError):
            # Keep default if conversion fails
            pass

    if "impressions" in metric and metric["impressions"] is not None:
        try:
            normalized["impressions"] = int(metric["impressions"])
        except (ValueError, TypeError):
            # Keep default if conversion fails
            pass

    # Handle CTR (could be a string with % or a float)
    if "ctr" in metric and metric["ctr"] is not None:
        if isinstance(metric["ctr"], str):
            # If it's already a string, ensure it has %
            if "%" not in metric["ctr"]:
                try:
                    ctr_value = float(metric["ctr"]) * 100
                    normalized["ctr"] = f"{ctr_value:.2f}%"
                except (ValueError, TypeError):
                    normalized["ctr"] = metric["ctr"]
            else:
                normalized["ctr"] = metric["ctr"]
        elif isinstance(metric["ctr"], (int, float)):
            # Convert numeric value to percentage string
            if metric["ctr"] <= 1:  # Assuming it's a ratio (0.0-1.0)
                normalized["ctr"] = f"{metric['ctr'] * 100:.2f}%"
            else:  # Assuming it's already a percentage (0-100)
                normalized["ctr"] = f"{metric['ctr']:.2f}%"

    # Handle average positions
    if "avg_positions" in metric and metric["avg_positions"] is not None:
        if isinstance(metric["avg_positions"], str):
            normalized["avg_positions"] = metric["avg_positions"]
        elif isinstance(metric["avg_positions"], (int, float)):
            normalized["avg_positions"] = f"{metric['avg_positions']:.1f}"
    elif "position" in metric and metric["position"] is not None:
        if isinstance(metric["position"], str):
            normalized["avg_positions"] = metric["position"]
        elif isinstance(metric["position"], (int, float)):
            normalized["avg_positions"] = f"{metric['position']:.1f}"

    return normalized


@dataclass
class KeywordAnalysisBase:
    section_text: str
    display: bool
    keyword_number_1: bool
    competitors: list[dict[str, Any]]
    keyword_placement_suggestions: list[dict[str, Any]]
    has_tracked_pages: bool


async def get_keyword_analysis_base(
    brief_id: int,
    db: AsyncSession,
) -> KeywordAnalysisBase:
    # Get brief
    stmt_b = (
        select(Brief)
        .where(Brief.id == brief_id, Brief.is_deleted == False)
        .options(selectinload(Brief.tracked_pages))
    )
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    if not brief.analysis_metadata:
        raise HTTPException(status_code=404, detail="Brief metadata not found")

    # Domestic analysis / rank / url / name
    domestic_analysis = await get_snapshot_analysis(brief_id, db)
    domestic_rank = domestic_analysis.get("number") or brief.analysis_metadata.get(
        "tracked_page_rank"
    )
    domestic_url = (
        brief.analysis_metadata.get("tracked_page_url")
        or brief.tracked_pages[0].main_url
        if brief.tracked_pages
        else None
    )

    try:
        domestic_name = urlparse(domestic_url).netloc if domestic_url else "Allianz"
    except Exception:
        domestic_name = "Allianz"

    # Section text/display
    stmt_bs = select(BriefSection).where(
        BriefSection.document_id == brief_id,
        BriefSection.name == "keyword_analysis",
    )
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    section_text = (
        section.content if section else f"Keyword analysis for '{brief.focus_keyword}'"
    )
    display = section.display if section else True

    # Tracked pages
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        # no placements, no competitors
        return KeywordAnalysisBase(
            section_text=section_text,
            display=display,
            keyword_number_1=False,
            competitors=[],
            keyword_placement_suggestions=[],
            has_tracked_pages=False,
        )

    tracked_page = tracked_pages[0]

    # Latest snapshot
    stmt_ps = (
        select(PageSnapshot)
        .where(PageSnapshot.tracked_page_id == tracked_page.id)
        .order_by(PageSnapshot.scraped_at.desc())
        .limit(1)
    )
    result_ps = await db.execute(stmt_ps)
    snapshot = result_ps.scalar_one_or_none()

    # Keyword placement suggestions (copied from your current code)
    keyword_placement_suggestions: list[dict[str, Any]] = []
    if snapshot:
        grouped_placements: dict[int, dict[str, Any]] = {}

        stmt_p = (
            select(Placement)
            .join(SnapshotHeading, Placement.snapshot_heading_id == SnapshotHeading.id)
            .join(PageSnapshot, SnapshotHeading.snapshot_id == PageSnapshot.id)
            .where(PageSnapshot.tracked_page_id == tracked_page.id)
            .order_by(SnapshotHeading.position, Placement.position)
        )
        result_p = await db.execute(stmt_p)
        all_placements = result_p.scalars().all()

        if all_placements:
            stmt_ps = (
                select(PageSnapshot)
                .join(SnapshotHeading, PageSnapshot.id == SnapshotHeading.snapshot_id)
                .where(SnapshotHeading.id == all_placements[0].snapshot_heading_id)
            )
            results_ps = await db.execute(stmt_ps)
            snapshot_with_placements = results_ps.scalar_one_or_none()
            if not snapshot_with_placements:
                logger.warning(
                    f"No snapshot found for snapshot heading {all_placements[0].snapshot_heading_id}"
                )
            else:
                stmt_sh = (
                    select(SnapshotHeading)
                    .join(PageSnapshot, SnapshotHeading.snapshot_id == PageSnapshot.id)
                    .where(
                        PageSnapshot.tracked_page_id == tracked_page.id,
                        PageSnapshot.id == snapshot_with_placements.id,
                    )
                    .order_by(SnapshotHeading.position)
                )
                result_sh = await db.execute(stmt_sh)
                headings = result_sh.scalars().all()
                for heading in headings:
                    if heading.id not in grouped_placements:
                        grouped_placements[heading.id] = {
                            "heading_id": heading.id,
                            "text": heading.text,
                            "type": f"h{heading.level}",
                            "suggestions": [],
                        }

        for placement in all_placements:
            heading = await placement.awaitable_attrs.heading
            brief_keyword = await placement.awaitable_attrs.brief_keyword
            keyword = await brief_keyword.awaitable_attrs.keyword

            if heading.id not in grouped_placements:
                grouped_placements[heading.id] = {
                    "heading_id": heading.id,
                    "text": heading.text,
                    "type": f"h{heading.level}",
                    "suggestions": [],
                }

            grouped_placements[heading.id]["suggestions"].append(
                {
                    "suggestion": keyword.keyword_text,
                    "number": keyword.volume or 0,
                    "keyword_id": brief_keyword.id,
                    "manual": placement.manual,
                    "placement_id": placement.id,
                }
            )

        keyword_placement_suggestions = list(grouped_placements.values())

    # Competitors (same logic as current endpoint)
    competitors = await crud_brief_competitors.get_primary_competitors(
        db, document_id=brief_id
    )
    if not competitors:
        logger.warning(f"No competitors found for brief {brief_id}")

    competitors_dicts = [
        {
            "position": c.competitor_page.page_metadata.get("position"),
            "name": c.competitor_page.domain,
            "url": c.competitor_page.url,
            "domestic": False,
        }
        for c in competitors
    ]
    competitors_dicts = sorted(
        competitors_dicts, key=lambda c: c["position"] or float("inf")
    )[: min(5, max(1, domestic_rank - 1 if domestic_rank else 1))]

    domestic_is_in_competitors = False
    if domestic_url:
        for i, competitor in enumerate(competitors_dicts):
            if (
                domestic_name.lower() == competitor["name"].lower()
                or competitor["url"] == domestic_url
            ):
                competitor["domestic"] = True
                domestic_is_in_competitors = True
                competitors_dicts = competitors_dicts[: i + 1]
                break

    if not domestic_is_in_competitors and domestic_url and domestic_rank:
        competitors_dicts.append(
            {
                "position": domestic_rank,
                "name": domestic_name,
                "url": domestic_url,
                "domestic": True,
            }
        )

    return KeywordAnalysisBase(
        section_text=section_text,
        display=display,
        keyword_number_1=False,
        competitors=competitors_dicts,
        keyword_placement_suggestions=keyword_placement_suggestions,
        has_tracked_pages=True,
    )


@router.get("/{brief_id}/keyword_analysis", response_model=BriefKeywordAnalysis)
async def get_brief_keyword_analysis(
    brief_id: int, db: AsyncSession = Depends(get_db)
) -> BriefKeywordAnalysis:
    base = await get_keyword_analysis_base(brief_id, db)

    # if no tracked pages, behave exactly as before:
    if not base.has_tracked_pages:
        return BriefKeywordAnalysis(
            section_text=base.section_text,
            display=base.display,
            keyword_number_1=base.keyword_number_1,
            keyword_suggestions={"competitors": [], "data": []},
            keyword_placement_suggestions=base.keyword_placement_suggestions,
        )

    # existing behaviour for keywords
    brief_keywords = await crud_brief_keyword.get_by_brief_for_frontend(
        db, document_id=brief_id, skip=0, limit=None
    )
    if not brief_keywords:
        logger.warning(f"No brief keywords found for brief {brief_id}")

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


@router.post(
    "/{brief_id}/keyword_analysis/preview", response_model=BriefKeywordAnalysis
)
async def preview_brief_keyword_analysis(
    brief_id: int,
    payload: KeywordScoringPreviewRequest,
    db: AsyncSession = Depends(get_db),
) -> BriefKeywordAnalysis:
    base = await get_keyword_analysis_base(brief_id, db)

    if not base.has_tracked_pages:
        # mirror real endpoint behaviour
        return BriefKeywordAnalysis(
            section_text=base.section_text,
            display=base.display,
            keyword_number_1=base.keyword_number_1,
            keyword_suggestions={"competitors": [], "data": []},
            keyword_placement_suggestions=base.keyword_placement_suggestions,
        )

    # 2) Load all BriefKeyword + Keyword.text rows (like get_by_brief_for_frontend, but no order by score)
    query = (
        select(BriefKeyword, Keyword.keyword_text)
        .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
        .where(BriefKeyword.document_id == brief_id)
    )
    result = await db.execute(query)
    rows: Sequence[tuple[BriefKeyword, str]] = result.tuples().all()
    if not rows:
        # same behaviour as real endpoint when there are no keywords
        return BriefKeywordAnalysis(
            section_text=base.section_text,
            display=base.display,
            keyword_number_1=base.keyword_number_1,
            keyword_suggestions={
                "competitors": base.competitors,
                "data": [],
            },
            keyword_placement_suggestions=base.keyword_placement_suggestions,
        )

    # 3) Build rows for compute_scores
    scoring_rows = [
        KeywordScoringRow(
            brief_keyword_id=bk.id,
            keyword_id=bk.keyword_id,
            intent=bk.intent,
            volume=bk.volume,
            competitor_usage=bk.competitor_usage,
            cosine_similarity=bk.cosine_similarity,
            kd=bk.kd,
        )
        for bk, _ in rows
    ]

    # Get primary intent (same as score_keywords)
    stmt_bk = select(BriefKeyword).where(
        BriefKeyword.document_id == brief_id,
        BriefKeyword.is_primary.is_(True),
    )
    primary_kw = (await db.execute(stmt_bk)).scalar_one_or_none()
    primary_intent = primary_kw.intent if primary_kw else None

    # 4) Compute scores with preview weights
    results = compute_scores(
        rows=scoring_rows,
        primary_intent=primary_intent,
        weights_raw=payload.weights,
    )

    # 5) Build overrides mapping and sort rows by preview score
    overrides: dict[int, KeywordScoringResult] = {
        r.brief_keyword_id: r for r in results
    }

    rows_sorted = sorted(
        rows,
        key=lambda pair: overrides[pair[0].id].score,
        reverse=True,
    )

    # 6) Reuse formatter to get EXACT same shape as the real endpoint
    # but with overridden scores / labels.
    keywords_for_frontend = await crud_brief_keyword.format_keywords_for_frontend(
        db,
        document_id=brief_id,
        rows=rows_sorted,
        overrides=overrides,
    )

    # 7) Build BriefKeywordAnalysis exactly like real endpoint
    return BriefKeywordAnalysis(
        section_text=base.section_text,
        display=base.display,
        keyword_number_1=base.keyword_number_1,
        keyword_suggestions={
            "competitors": base.competitors,
            "data": keywords_for_frontend,  # from formatter with overrides
        },
        keyword_placement_suggestions=base.keyword_placement_suggestions,
    )


@router.get("/{brief_id}/competitor_analysis", response_model=BriefCompetitorAnalysis)
async def get_brief_competitor_analysis(brief_id: int, db: AsyncSession = Depends(get_db)) -> BriefCompetitorAnalysis:
    """Get competitor analysis data of a brief."""
    stmt = (
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False).options(selectinload(Brief.tracked_pages))
    )
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Use the new service function to get competitor analysis data
    competitor_analysis = await get_competitor_analysis(brief_id, db)
    domestic_analysis = await get_snapshot_analysis(brief_id, db)
    domestic_rank = domestic_analysis.get("number", 6)
    domestic_url = domestic_analysis.get("url") or brief.tracked_pages[0].main_url

    if domestic_rank == 1:
        return BriefCompetitorAnalysis(
            section_text=competitor_analysis.section_text,
            display=competitor_analysis.display,
            competitors=[domestic_analysis],
            average_word_count=None,
            common_topics=[],
            domestic_is_first=True,
        )
    # logger.debug(domestic_analysis)
    # Convert Competitor objects to dictionaries
    competitors_dict = []
    for competitor in competitor_analysis.competitors[: domestic_rank - 1]:
        # Use model_dump() to convert Pydantic model to dict
        if hasattr(competitor, "model_dump"):
            competitor_dict = competitor.model_dump()
        # Fallback for older Pydantic versions or if it's already a dict
        elif hasattr(competitor, "dict"):
            competitor_dict = competitor.dict()
        else:
            competitor_dict = dict(competitor)
        if competitor_dict.get("url") == domestic_url:
            break
        competitors_dict.append(competitor_dict)

    if len(competitors_dict) < 5 and domestic_rank > 5:
        domestic_analysis["ranking"] = len(competitors_dict) + 1
        domestic_analysis["number"] = len(competitors_dict) + 1
    # Convert from CompetitorAnalysisResponse to BriefCompetitorAnalysis
    return BriefCompetitorAnalysis(
        section_text=competitor_analysis.section_text or "",
        display=competitor_analysis.display,
        competitors=competitors_dict + [domestic_analysis],
        average_word_count=None,  # Not implemented yet
        common_topics=[],  # Not implemented yet
    )


@router.get("/{brief_id}/seo_structure", response_model=BriefSEOStructure)
async def get_brief_seo_structure(brief_id: int, db: AsyncSession = Depends(get_db)) -> BriefSEOStructure:
    """Get SEO structure recommendations of a brief."""
    # Get the brief
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get section data
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == "seo_structure")
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    # Get the tracked page associated with this brief
    stmt_tp = select(TrackedPage).where(TrackedPage.document_id == brief_id, TrackedPage.is_deleted == False)
    result_tp = await db.execute(stmt_tp)
    tracked_page = result_tp.scalar_one_or_none()

    if not tracked_page:
        # Return default empty structure if no tracked page
        return BriefSEOStructure(
            section_text=section.content
            if section
            else "SEO structure recommendations will be available after processing",
            display=section.display if section else True,
            headlines=[],
            social={
                "og_title": "",
                "og_description": "",
                "og_type": "",
                "og_image": "",
                "og_url": "",
                "og_site_name": "",
            },
            indexability={
                "canonical_url": "",
                "robots_txt": "",
                "robots_meta_tag": "",
                "x_robots_tag": "",
                "sitemaps": [],
            },
            meta={"title": "", "description": ""},
            cta=0,
            images=[],
            infographics=[],
            external_links=[],
            internal_links=[],
            links=[],
        )

    # Get the latest page snapshot
    stmt_ps = (
        select(PageSnapshot)
        .where(PageSnapshot.tracked_page_id == tracked_page.id)
        .order_by(PageSnapshot.scraped_at.desc())
        .limit(1)
    )
    result_ps = await db.execute(stmt_ps)
    snapshot = result_ps.scalar_one_or_none()

    if not snapshot or not snapshot.content_analysis:
        # Return default empty structure if no snapshot or content analysis
        return BriefSEOStructure(
            section_text=section.content
            if section
            else "SEO structure recommendations will be available after processing",
            display=section.display if section else True,
            headlines=[],
            social={
                "og_title": "",
                "og_description": "",
                "og_type": "",
                "og_image": "",
                "og_url": "",
                "og_site_name": "",
            },
            indexability={
                "canonical_url": "",
                "robots_txt": "",
                "robots_meta_tag": "",
                "x_robots_tag": "",
                "sitemaps": [],
            },
            meta={"title": "", "description": ""},
            cta=0,
            images=[],
            infographics=[],
            external_links=[],
            internal_links=[],
            links=[],
        )

    # Get headings from the snapshot
    stmt_sh = (
        select(SnapshotHeading).where(SnapshotHeading.snapshot_id == snapshot.id).order_by(SnapshotHeading.position)
    )
    result_sh = await db.execute(stmt_sh)
    headings = result_sh.scalars().all()

    # Format headings according to the expected schema
    formatted_headlines = []
    for heading in headings:
        formatted_headlines.append({"type": f"h{heading.level}", "text": heading.text})

    # Extract SEO data from content_analysis
    content_analysis = snapshot.content_analysis or {}
    seo_metrics = content_analysis.get("seo_metrics", {})
    content_elements = content_analysis.get("content_elements", {})
    structured_data = content_analysis.get("structured_data", {})
    visual_elements = content_analysis.get("visual_elements", {})
    # Extract social/OG data
    social_data = {
        "og_title": "",
        "og_description": "",
        "og_type": "",
        "og_image": "",
        "og_url": "",
        "og_site_name": "",
    }

    # Extract OpenGraph data from content_analysis
    if "structured_data" in content_analysis and "by_type" in content_analysis["structured_data"]:
        structured_data = content_analysis["structured_data"]

        # Check if opengraph data exists in by_type
        if "opengraph" in structured_data["by_type"]:
            og_data = structured_data["by_type"]["opengraph"]

            # Map OpenGraph properties to our response format
            if isinstance(og_data, dict):
                # Direct mapping of properties
                social_data["og_title"] = og_data.get("og:title", "")
                social_data["og_description"] = og_data.get("og:description", "")
                social_data["og_type"] = og_data.get("og:type", "")
                social_data["og_image"] = og_data.get("og:image", "")
                social_data["og_url"] = og_data.get("og:url", "")
                social_data["og_site_name"] = og_data.get("og:site_name", "")

    # Fallback: If no OpenGraph data found in content_analysis, try to extract directly from HTML
    if not any(social_data.values()) and snapshot.raw_html is not None:
        # Parse HTML with BeautifulSoup
        soup = BeautifulSoup(snapshot.raw_html, "html.parser")

        # Find all meta tags with property attributes (OpenGraph uses these)
        og_tags = cast(
            Sequence[Tag],
            soup.find_all("meta", property=lambda x: x and x.startswith("og:")),
        )

        for tag in og_tags:
            prop = tag.get("property", "")
            content = cast(str, tag.get("content", "") or "")

            if prop == "og:title":
                social_data["og_title"] = content
            elif prop == "og:description":
                social_data["og_description"] = content
            elif prop == "og:type":
                social_data["og_type"] = content
            elif prop == "og:image":
                social_data["og_image"] = content
            elif prop == "og:url":
                social_data["og_url"] = content
            elif prop == "og:site_name":
                social_data["og_site_name"] = content

    # Ensure social data values are strings, not None
    for key in social_data:
        if social_data[key] is None:
            social_data[key] = ""

    # Extract meta data
    meta_tags = seo_metrics.get("meta_tags", {})
    meta_data = {"title": meta_tags.get("title", ""), "description": meta_tags.get("description", "")}

    # Ensure meta values are strings, not None
    if meta_data["title"] is None:
        meta_data["title"] = ""
    if meta_data["description"] is None:
        meta_data["description"] = ""

    # Extract indexability data
    indexability_data = {
        "canonical_url": meta_tags.get("canonical", ""),
        "robots_txt": "",  # This might need to be extracted from another location
        "robots_meta_tag": meta_tags.get("robots", "") or "",
        "x_robots_tag": "",  # This might need to be extracted from HTTP headers
        "sitemaps": [],  # This might need to be extracted from another location
    }

    # Ensure indexability values are strings, not None
    if indexability_data["canonical_url"] is None:
        indexability_data["canonical_url"] = ""
    if indexability_data["robots_meta_tag"] is None:
        indexability_data["robots_meta_tag"] = ""

    # Extract images data
    images_data = []
    image_details: list[dict[str, Any]] = get_nested(content_elements, ["images", "details"], [])
    if image_details:
        for img in image_details:
            images_data.append(
                {"alt": img.get("alt", "") or "", "title": img.get("title", "") or "", "url": img.get("src", "") or ""}
            )
    elif visual_elements.get("images", {}):
        img_count = get_nested(visual_elements, ["images", "count"], 0)
        with_alt = get_nested(visual_elements, ["images", "with_alt"], 0)
        without_alt = img_count - with_alt
        images_data = [{"alt": "", "title": "placeholder", "url": ""}] * without_alt
        images_data.extend([{"alt": "placeholder", "title": "placeholder", "url": ""}] * with_alt)

    # Extract links data
    internal_links = []
    external_links = []

    source = (
        content_elements
        if get_nested(content_elements, ["links"], {})
        else (visual_elements if get_nested(visual_elements, ["links"], {}) else None)
    )

    def extract_links(link_data: list[dict[str, str]]) -> list[dict[str, str]]:
        return [
            {
                "text": link.get("text", "") or "",
                "url": link.get("href", "") or "",
                "type": link.get("type", "text") or "text",
            }
            for link in link_data
        ]

    if source:
        internal_links = extract_links(get_nested(source, ["links", "internal_links"], []))
        external_links = extract_links(get_nested(source, ["links", "external_links"], []))

    # Combine all links for the "links" field
    all_links = internal_links + external_links

    # Get CTA count
    cta_count = get_nested(content_elements, ["ctas", "count"], 0)

    # Build and return the complete response
    return BriefSEOStructure(
        section_text=section.content if section else "SEO structure analysis of the page",
        display=section.display if section else True,
        headlines=formatted_headlines,
        social=social_data,
        indexability=indexability_data,
        meta=meta_data,
        cta=cta_count,
        images=images_data,
        infographics=[],  # We might need to identify these separately
        external_links=external_links,
        internal_links=internal_links,
        links=all_links,
    )


@router.get("/{brief_id}/content_analysis", response_model=BriefContentAnalysis)
async def get_brief_content_analysis(brief_id: int, db: AsyncSession = Depends(get_db)) -> BriefContentAnalysis:
    """Get content analysis data of a brief."""
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get section data
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == "content_analysis")
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    return BriefContentAnalysis(
        section_text=section.content if section else "Content analysis will be available after processing",
        display=section.display if section else True,
        readability_score=None,
        content_gaps=[],
        improvement_suggestions=[],
        word_count=None,
    )


@router.put("/{brief_id}/section_text", response_model=dict)
async def update_section_text(
    brief_id: int, update: SectionTextUpdate, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Update section text for a brief."""
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Validate text is not empty
    if not update.text.strip():
        raise HTTPException(status_code=422, detail="Section text cannot be empty")

    # Get or create section
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == update.section)
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    if not section:
        section = BriefSection(document_id=brief_id, name=update.section, content=update.text, display=True)
        db.add(section)
    else:
        section.content = update.text

    await db.commit()

    return {"status": "success", "message": "Section text updated"}


@router.put("/{brief_id}/section_display", response_model=dict)
async def update_section_display(
    brief_id: int, update: SectionDisplayUpdate, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Update section display status for a brief."""
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get or create section
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == update.section)
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    if not section:
        section = BriefSection(document_id=brief_id, name=update.section, content="", display=update.status)
        db.add(section)
    else:
        section.display = update.status

    await db.commit()

    return {"status": "success", "message": "Section display status updated"}


@router.put("/{brief_id}/section_heading", response_model=dict)
async def update_section_heading(
    brief_id: int, update: SectionHeadingUpdate, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Update section heading for a brief."""
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Validate heading is not empty
    if not update.heading.strip():
        raise HTTPException(status_code=422, detail="Section heading cannot be empty")

    # Get or create section
    stmt_bs = select(BriefSection).where(BriefSection.document_id == brief_id, BriefSection.name == update.section)
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    if not section:
        # If section doesn't exist, create a new one with the heading
        # Get template for brief's language
        template_query = select(SectionTemplate).where(
            SectionTemplate.language == brief.language,
            SectionTemplate.section_type == update.section,
            SectionTemplate.is_deleted == False,
        )
        template_result = await db.execute(template_query)
        template = template_result.scalar_one_or_none()

        content = template.default_text if template else ""

        section = BriefSection(
            document_id=brief_id,
            name=update.section,
            content=content,
            display=True,
            heading=update.heading,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            template_id=template.id if template else None,
        )
        db.add(section)
    else:
        # Update existing section heading
        section.heading = update.heading
        section.updated_at = datetime.now(UTC)

    await db.commit()

    return {"status": "success", "message": "Section heading updated"}


@router.post("/{brief_id}/keyword_placements", response_model=KeywordPlacementResponse)
async def create_keyword_placement(
    brief_id: int,
    placement: KeywordPlacementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> KeywordPlacementResponse:
    """Create a new keyword placement."""
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Verify heading exists
    stmt_sh = select(SnapshotHeading).where(SnapshotHeading.id == placement.heading_id)
    result_sh = await db.execute(stmt_sh)
    heading = result_sh.scalar_one_or_none()
    if not heading:
        raise HTTPException(status_code=404, detail="Heading not found")

    # Verify keyword exists
    stmt_bk = select(BriefKeyword).where(BriefKeyword.id == placement.keyword_data_id)
    result_bk = await db.execute(stmt_bk)
    keyword = result_bk.scalar_one_or_none()
    if not keyword:
        raise HTTPException(status_code=404, detail="Keyword not found")

    # Create placement
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        raise HTTPException(status_code=400, detail="Brief has no tracked pages")

    new_placement = Placement(
        brief_keyword_id=keyword.id,
        snapshot_heading_id=heading.id,
        manual=placement.manual,
        tracked_page_id=tracked_pages[0].id,  # Use first tracked page
        keyword_id=keyword.keyword_id,
        position=heading.position,
        date=datetime.now(UTC),
    )

    db.add(new_placement)
    await db.commit()
    await db.refresh(new_placement)

    return KeywordPlacementResponse(
        placement_id=new_placement.id,
        heading_id=new_placement.snapshot_heading_id,
        keyword_data_id=new_placement.brief_keyword_id,
        manual=new_placement.manual,
        position=new_placement.position,
        date=new_placement.date,
    )


@router.delete("/keyword_placements/{placement_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_keyword_placement(
    placement_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> None:
    """Delete a keyword placement."""
    # Verify placement exists
    stmt = select(Placement).where(Placement.id == placement_id)
    result = await db.execute(stmt)
    placement = result.scalar_one_or_none()
    if not placement:
        raise HTTPException(status_code=404, detail="Placement not found")

    # Delete placement
    await db.delete(placement)
    await db.commit()

    return None


@router.post("/{brief_id}/recalculate_placements", response_model=dict[str, Any])
async def recalculate_placements(
    brief_id: int,
    force: bool = True,  # Default to True to force recalculation
    only_missing: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> dict[str, Any]:
    """Trigger recalculation of AI keyword placement suggestions.

    This will enqueue an ARQ task to analyze and create keyword placements. If force=True, it will recalculate even if
    placements already exist.
    """
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Check if brief has keywords
    stmt_bk = select(BriefKeyword).where(BriefKeyword.document_id == brief_id, BriefKeyword.is_deleted == False)
    result_bk = await db.execute(stmt_bk)
    keywords = result_bk.scalars().all()
    if not keywords:
        raise HTTPException(status_code=400, detail="Brief has no keywords")

    # Check if brief has tracked pages
    tracked_pages = await brief.awaitable_attrs.tracked_pages
    if not tracked_pages:
        raise HTTPException(status_code=400, detail="Brief has no tracked pages")

    # Enqueue ARQ task
    job = await arq_redis.enqueue_job(
        "process_keyword_placement_for_graph",
        brief_id,
        force,  # Pass the force parameter to the task
        only_missing,
        _job_id=f"keyword_placements_{brief_id}_{datetime.now(UTC).timestamp()}",
    )
    if job is None:
        logger.error("Failed to enqueue ARQ job for keyword placement analysis")
        raise HTTPException(
            status_code=500, detail="Failed to enqueue keyword placement task"
        )

    return {
        "status": "success",
        "message": "Keyword placement analysis triggered",
        "job_id": job.job_id,
    }


@router.get("/{brief_id}/processing-status", response_model=dict[str, Any])
async def get_brief_processing_status(
    brief_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get detailed processing status for a brief.

    Returns status information for each step in the processing pipeline with percentage completion and current operation
    details.
    """
    # Get polling frequency from Redis to detect potential connection issues
    redis = request.app.state.arq_redis
    poll_key = f"brief_status_poll:{brief_id}"
    rate_limit_cache_key = f"brief_status_cache:{brief_id}"

    try:
        # Track polling frequency
        tr = redis.pipeline()
        tr.incr(poll_key)
        tr.expire(poll_key, 10)  # Reset after 10 seconds
        poll_results = await tr.execute()
        poll_count = poll_results[0]

        # Rate limit - if more than 5 requests in 10 seconds, use cached data
        if poll_count > 5:
            logger.warning(f"Excessive polling detected for brief {brief_id}: {poll_count} requests in 10 seconds")

            # Try to retrieve cached response first
            cached_data = await redis.get(rate_limit_cache_key)
            if cached_data:
                try:
                    return json.loads(cached_data.decode("utf-8") if isinstance(cached_data, bytes) else cached_data)
                except Exception as e:
                    logger.error(f"Error parsing cached data: {str(e)}")
                    # Fall through to normal processing if cache fails

    except Exception as e:
        logger.error(f"Redis rate limiting error: {str(e)}")
        # Don't block the main functionality if this monitoring fails
        pass

    try:
        # Verify brief exists and user has access
        brief = await crud_briefs.get(db=db, id=brief_id)
        if not brief:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Brief {brief_id} not found")

        # Check if user has access to this brief
        if not current_user.is_superuser and brief.tenant_id not in [t.id for t in current_user.tenants]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions to access this brief"
            )

        # Get shared Redis connection from app state
        redis = request.app.state.arq_redis

        # Use the brief_id as a cache key to reduce Redis operations
        cache_key = f"brief_status_cache:{brief_id}"

        # Try to get cached data first (cache for 2 seconds to reduce Redis load)
        tr = redis.pipeline()
        tr.get(cache_key)
        tr.ttl(cache_key)
        cache_results = await tr.execute()
        cached_data = cache_results[0]
        ttl = cache_results[1]

        # If cached data exists and TTL is greater than 0, use it
        if cached_data and ttl > 0:
            try:
                return json.loads(cached_data.decode("utf-8") if isinstance(cached_data, bytes) else cached_data)
            except:
                # If cache parsing fails, continue with normal flow
                pass

        # Look for graph-based processing status key first
        graph_key = f"brief:{brief_id}:task_chain"
        task_graph_key = f"task_graph:brief_{brief_id}"

        # Check if graph keys exist
        tr = redis.pipeline()
        tr.exists(graph_key)
        tr.exists(task_graph_key)
        key_results = await tr.execute()

        graph_key_exists = key_results[0]
        task_graph_exists = key_results[1]

        # Initialize response data with brief status
        response_data = {
            "brief_id": brief_id,
            "status": brief.status,
            "progress": 0,
            "current_task": "",
            "tasks": {},
            "errors": [],
            "started_at": None,
            "updated_at": None,
        }

        if graph_key_exists:
            # Use the graph-based status format
            try:
                # Get all data from the graph key
                graph_data = await redis.hgetall(graph_key)

                # Convert bytes to strings if needed
                graph_data = {
                    k.decode("utf-8") if isinstance(k, bytes) else k: v.decode("utf-8") if isinstance(v, bytes) else v
                    for k, v in graph_data.items()
                }

                # Extract task data
                tasks_str = graph_data.get("tasks", "{}")
                tasks = json.loads(tasks_str) if tasks_str else {}

                # Extract errors
                errors_str = graph_data.get("errors", "[]")
                errors = json.loads(errors_str) if errors_str else []

                # Format task data to match expected format
                formatted_tasks = {}
                for task_name, task_data in tasks.items():
                    formatted_tasks[task_name] = {
                        "completed": task_data.get("completed", False),
                        "started_at": task_data.get("started_at"),
                        "completed_at": task_data.get("completed_at"),
                        "status": "completed" if task_data.get("completed") else "in_progress",
                    }

                # Calculate progress based on completed tasks
                completed_tasks = sum(1 for t in tasks.values() if t.get("completed", False))
                total_tasks = len(tasks) if tasks else 1
                overall_progress = (completed_tasks / total_tasks) * 100 if total_tasks > 0 else 0

                # Build the response
                response_data.update(
                    {
                        "current_task": graph_data.get("current_task", ""),
                        "progress": round(float(graph_data.get("progress", overall_progress)), 2),
                        "tasks": formatted_tasks,
                        "errors": errors,
                        "started_at": graph_data.get("started_at"),
                        "updated_at": graph_data.get("updated_at"),
                    }
                )
            except Exception as e:
                logger.error(f"Error parsing graph data: {str(e)}")
                # Fall back to brief metadata if available
                if (
                    brief.analysis_metadata
                    and "processing_progress" in brief.analysis_metadata
                ):
                    progress_data = brief.analysis_metadata["processing_progress"]
                    response_data.update(
                        {
                            "progress": progress_data.get("progress", 0),
                            "current_task": progress_data.get("current_task", ""),
                            "status": progress_data.get("status", brief.status),
                            "started_at": progress_data.get("started_at"),
                            "updated_at": progress_data.get("updated_at"),
                        }
                    )

        elif task_graph_exists:
            # If task graph exists but not the brief key, get data from task graph
            try:
                # Get task graph status
                graph_status = await redis.hget(task_graph_key, "status")
                graph_status = graph_status.decode("utf-8") if isinstance(graph_status, bytes) else graph_status

                # Get error if any
                graph_error = await redis.hget(task_graph_key, "error")
                error_str = graph_error.decode("utf-8") if isinstance(graph_error, bytes) and graph_error else ""

                # Get task count and start/end times
                task_count = await redis.hget(task_graph_key, "task_count")
                task_count = int(task_count.decode("utf-8")) if isinstance(task_count, bytes) else int(task_count or 0)

                start_time = await redis.hget(task_graph_key, "start_time")
                start_time = start_time.decode("utf-8") if isinstance(start_time, bytes) else start_time

                end_time = await redis.hget(task_graph_key, "end_time")
                end_time = end_time.decode("utf-8") if isinstance(end_time, bytes) else end_time

                # Find task keys for this graph
                task_pattern = f"task:brief_{brief_id}:*"
                task_keys = await redis.keys(task_pattern)

                # Get status of each task
                formatted_tasks = {}
                completed_count = 0
                current_task = ""

                for task_key in task_keys:
                    task_key_str = task_key.decode("utf-8") if isinstance(task_key, bytes) else task_key
                    task_name = task_key_str.split(":")[-1]

                    task_data = await redis.hgetall(task_key)
                    task_data = {
                        k.decode("utf-8") if isinstance(k, bytes) else k: v.decode("utf-8")
                        if isinstance(v, bytes)
                        else v
                        for k, v in task_data.items()
                    }

                    task_status = task_data.get("status", "pending")

                    if task_status == "running":
                        current_task = task_name

                    if task_status == "completed":
                        completed_count += 1

                    formatted_tasks[task_name] = {
                        "completed": task_status == "completed",
                        "started_at": task_data.get("start_time"),
                        "completed_at": task_data.get("end_time"),
                        "status": task_status,
                    }

                # Calculate progress
                progress = (completed_count / max(task_count, 1)) * 100

                # Build errors list
                errors = []
                if error_str:
                    errors.append(
                        {"task": "overall_processing", "error": error_str, "timestamp": end_time or start_time}
                    )

                # Update response
                response_data.update(
                    {
                        "current_task": current_task,
                        "progress": round(progress, 2),
                        "tasks": formatted_tasks,
                        "errors": errors,
                        "started_at": start_time,
                        "updated_at": end_time or start_time,
                        "status": graph_status,
                    }
                )
            except Exception as e:
                logger.error(f"Error parsing task graph data: {str(e)}")

        else:
            # Fallback to brief metadata if available
            if (
                brief.analysis_metadata
                and "processing_progress" in brief.analysis_metadata
            ):
                progress_data = brief.analysis_metadata["processing_progress"]
                if (
                    progress_data.get("progress") is not None
                    and progress_data.get("progress") == 100
                ):
                    # If progress is 100%, ensure status is marked as draft, and processing is completed
                    brief.status = "draft"
                    brief.analysis_metadata["processing_progress"][
                        "status"
                    ] = "completed"
                    brief.completed_at = datetime.now(UTC)
                    await db.commit()
                response_data.update(
                    {
                        "progress": progress_data.get("progress", 0),
                        "current_task": progress_data.get("current_task", ""),
                        "status": progress_data.get("status", brief.status),
                        "started_at": progress_data.get("started_at"),
                        "updated_at": progress_data.get("updated_at"),
                    }
                )

        # Cache the response for future use
        try:
            # Regular cache for normal operation
            await redis.setex(cache_key, 2, json.dumps(response_data))

            # Also store in the rate limit cache with longer duration
            # This ensures we have a valid response even when rate limited
            await redis.setex(rate_limit_cache_key, 10, json.dumps(response_data))
        except Exception as e:
            logger.error(f"Error caching response: {str(e)}")
            # If caching fails, just continue
            pass

        # If the brief is stuck in an in-progress state for over an hour, re-trigger processing
        if response_data.get("status", brief.status) in (
            "in_progress",
            "processing",
            "running",
        ):
            now_time = datetime.now(UTC)
            time_since_brief_update = now_time - (
                brief.updated_at
                if brief.updated_at
                else datetime(1970, 1, 1, tzinfo=UTC)
            )
            progress_data = (
                brief.analysis_metadata["processing_progress"]
                if brief.analysis_metadata
                and "processing_progress" in brief.analysis_metadata
                else {}
            )

            time_since_analysis_update = now_time - (
                datetime.fromtimestamp(float(progress_data.get("updated_at", 0)), UTC)
                or datetime(1970, 1, 1, tzinfo=UTC)
            )
            if time_since_brief_update > timedelta(
                hours=1
            ) and time_since_analysis_update > timedelta(hours=1):
                _ = await process_brief(
                    brief_id=brief.id,
                    request=request,
                    background_tasks=background_tasks,
                    force=True,
                    db=db,
                    current_user=current_user,
                )
                logger.info(
                    f"Re-triggered processing for brief {brief_id} due to stale status"
                )

        return response_data

    except Exception as e:
        logger.error(f"Error getting processing status for brief {brief_id}: {str(e)}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to get processing status")


@router.post("/{brief_id}/attach_missing_sections", response_model=dict)
async def attach_sections_to_brief(
    brief_id: int, request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    """Attach missing section templates to a brief.

    This will add any required sections that don't already exist but won't modify existing sections.
    """
    # Verify brief exists
    stmt_b = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()

    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Queue the background task to attach missing sections
    try:
        # Get Redis from app state - don't close it as it's managed by the app
        redis = request.app.state.arq_redis
        if not redis:
            raise HTTPException(status_code=500, detail="Background task service unavailable")

        # Create a deterministic job ID to prevent duplicate jobs
        job_id = f"attach_sections:{brief_id}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}"

        # Enqueue job without tracking
        job = await redis.enqueue_job("attach_missing_sections", brief_id, _job_id=job_id)

        if not job:
            return {
                "status": "already_processing",
                "message": "A similar job is already in progress or completed recently",
            }

        return {"status": "success", "message": "Background task started to attach missing sections"}

    except Exception as e:
        logger.exception(f"Error enqueuing task to attach sections: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to start background task")


@router.post("/{brief_id}/refresh_performance", response_model=dict[str, Any])
async def refresh_brief_performance(
    brief_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> dict[str, Any]:
    """Refresh performance metrics for a brief."""
    # Validate that the brief exists
    brief = await db.get(Brief, brief_id)
    if not brief:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Brief with ID {brief_id} not found")

    # Get tracked pages to validate that we have at least one
    tracked_pages_result = await db.execute(
        select(TrackedPage).where(TrackedPage.document_id == brief_id).where(TrackedPage.is_deleted == False)  # noqa: E712
    )
    tracked_pages = tracked_pages_result.scalars().all()

    if not tracked_pages:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Brief must have at least one tracked page to fetch performance data",
        )

    try:
        job_id = f"fetch_page_performance_{brief_id}"

        # Check if job is already running
        job_status = None
        try:
            from src.app.core.worker.utils import get_job_status_safely

            job_status = await get_job_status_safely(job_id, arq_redis, "unknown")

            if job_status in ["queued", "in_progress", "started"]:
                return {
                    "status": "job_already_running",
                    "message": f"Performance metrics refresh already in progress for brief {brief_id}",
                    "job_status": job_status,
                }
        except Exception as e:
            logger.warning(f"Error checking job status: {str(e)}")

        # Enqueue job
        job = await arq_redis.enqueue_job(
            "fetch_page_performance",
            brief_id,
            force_refresh=True,  # Force refresh even if we have recent data
            _job_id=job_id,
        )

        # Update brief metadata to indicate refresh is in progress
        brief.analysis_metadata = {
            **(brief.analysis_metadata or {}),
            "performance_metrics_refresh_requested_at": datetime.now(UTC).isoformat(),
            "performance_metrics_refresh_status": "in_progress",
        }
        await db.commit()

        # Return success response with job details
        return {
            "status": "refresh_initiated",
            "message": "Performance metrics refresh has been initiated",
            "brief_id": brief_id,
            "job_id": job_id,
        }

    except Exception as e:
        # Provide detailed error information
        logger.error(f"Error initiating performance metrics refresh for brief {brief_id}: {str(e)}")

        # Log stack trace for debugging
        import traceback

        logger.error(f"Exception traceback: {traceback.format_exc()}")

        # Update brief metadata to indicate refresh failed
        try:
            brief.analysis_metadata = {
                **(brief.analysis_metadata or {}),
                "performance_metrics_refresh_requested_at": datetime.now(
                    UTC
                ).isoformat(),
                "performance_metrics_refresh_status": "error",
                "performance_metrics_refresh_error": str(e),
            }
            await db.commit()
        except Exception as db_error:
            logger.error(f"Error updating brief metadata: {str(db_error)}")

        # Raise HTTP exception with the error detail
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error initiating performance metrics refresh",
        )


@router.post("/{brief_id}/process-section/{section_name}", response_model=dict)
async def process_brief_section(
    brief_id: int,
    section_name: str,
    request: Request,
    background_tasks: BackgroundTasks,
    force: bool = False,  # Add force parameter with default False
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Process a specific section of a brief.

    This endpoint allows triggering a specific part of the content analysis pipeline:
    - content_analysis: Process content analysis for tracked and competitor pages
    - keyword_extraction: Extract and analyze keywords
    - serp_search: Find competitor pages via SERP API
    - semrush_data: Fetch SEMrush data for keywords

    Args:
        brief_id: ID of the Brief to process
        section_name: Name of the section to process
        request: FastAPI request object
        background_tasks: FastAPI background tasks
        force: If True, will force reprocessing even if data already exists
        db: Database session
        current_user: Current authenticated user

    Returns:
        Status message indicating the section processing was started

    Raises:
        HTTPException: If brief not found, user doesn't have permission, or section name is invalid
    """
    # Verify brief exists and user has access
    brief = await crud_briefs.get(db=db, id=brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    # Get the user's first tenant_id
    stmt_tu = select(TenantUser).where(TenantUser.user_id == current_user.id, TenantUser.is_deleted == False).limit(1)
    result_tu = await db.execute(stmt_tu)
    tenant_user = result_tu.scalar_one_or_none()

    if not tenant_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is not associated with any tenant")

    # Check if user has access to this brief
    if not current_user.is_superuser and brief.tenant_id != tenant_user.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions to process this brief"
        )

    # Validate section name
    valid_sections = ["content_analysis", "keyword_extraction", "serp_search", "competitor_scraping", "semrush_data"]
    if section_name not in valid_sections:
        raise HTTPException(
            status_code=400, detail=f"Invalid section name. Valid sections are: {', '.join(valid_sections)}"
        )

    # Create ARQ job context
    ctx = {"tenant_id": tenant_user.tenant_id, "user_id": current_user.id}

    # Get ARQ Redis connection
    redis = request.app.state.arq_redis
    if not redis:
        raise HTTPException(status_code=500, detail="Redis connection not available")

    try:
        # Generate a deterministic job ID
        job_id = f"{section_name}_{brief_id}_{int(time.time())}"

        # Different function names based on section - FIXED to match registered functions in worker.py
        function_name_map = {
            "content_analysis": "process_content_analysis_for_graph",
            "keyword_extraction": "extract_keywords",
            "serp_search": "serp_api_search",
            "competitor_scraping": "scrape_competitor",
            "semrush_data": "process_semrush_data",  # Added new section mapping
        }

        function_name = function_name_map.get(section_name)

        # Enqueue the job with force parameter for semrush_data
        if section_name == "semrush_data":
            # Explicitly include force parameter for semrush_data
            job = await redis.enqueue_job(
                function_name,
                brief_id,
                force=force,  # Pass force parameter explicitly
                _job_id=job_id,
                _queue_name=settings.WORKER_QUEUE_NAME,
                _ctx=ctx,
            )
        else:
            # Use standard approach for other sections
            job = await redis.enqueue_job(
                function_name, brief_id, _job_id=job_id, _queue_name=settings.WORKER_QUEUE_NAME, _ctx=ctx
            )

        # Update brief status
        brief.status = "processing"
        await db.commit()

        return {"status": "success", "message": f"Started processing section: {section_name}", "job_id": job_id}

    except Exception as e:
        logger.error(f"Error enqueueing section processing job: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to start section processing")


@router.put("/{brief_id}/addKeywords")
async def create_brief_keyword(
    *,
    brief_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
    keywords_in: BatchKeywordCreate,
) -> list:
    """Create new brief keyword."""
    logger.debug(keywords_in)
    brief_keyword_ids = []
    skipped_brief_keyword_ids = []
    brief = await db.get(Brief, brief_id)
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    language = brief.language.value
    for keyword in keywords_in.keywords:
        try:
            keyword_obj = await crud_keyword.get_by_text(
                db=db, keyword_text=keyword, language=language
            )
            if not keyword_obj:
                logger.debug(f"Keyword {keyword} not found, creating...")
                keyword_obj = await crud_keyword.create(
                    db=db, obj_in=KeywordCreate(keyword_text=keyword, language=language)
                )
            logger.debug(f"keyword id: {keyword_obj.id}")
            brief_keyword_obj = await crud_brief_keyword.get_by_brief_and_keyword(
                db=db, document_id=brief_id, keyword_id=keyword_obj.id
            )
            if brief_keyword_obj:
                logger.debug(f"Brief keyword found, id: {brief_keyword_obj.id}")
                logger.debug(f"Brief keyword {keyword} already exists, skipping...")
                await crud_brief_keyword.update(
                    db=db,
                    db_obj=brief_keyword_obj,
                    obj_in=BriefKeywordUpdate(suggested=True, is_deleted=False),
                )
                skipped_brief_keyword_ids.append(brief_keyword_obj.id)
                continue
            else:
                brief_keyword_obj = await crud_brief_keyword.create(
                    db=db,
                    obj_in=BriefKeywordCreate(
                        document_id=brief_id,
                        keyword_id=keyword_obj.id,
                        suggested=True,
                        status="processing",
                        source="manual_addition",
                    ),
                )
                logger.debug(f"Created brief keyword {keyword}")
                brief_keyword_ids.append(brief_keyword_obj.id)
        except Exception as e:
            logger.error(f"Error creating brief keyword for {keyword}: {e}")
            raise HTTPException(status_code=500)
    try:
        keyword_list_hash = hashlib.md5((str(brief_id) + str(brief_keyword_ids)).encode()).hexdigest()
        populate_data_job_id = get_deterministic_job_id(
            "populate_keyword_data", brief_id, f"manual_addition_{keyword_list_hash}"
        )
        job_status = await get_job_status_safely(populate_data_job_id, arq_redis)
        if job_status not in ["queued", "in_progress"]:
            result = await execute_task_with_progress(
                redis=arq_redis,
                task_key=populate_data_job_id,
                task_name="populate_keyword_data",
                document_id=brief_id,
                task_function=populate_keyword_data,
                function_args=[{"redis": arq_redis}, brief_id, brief_keyword_ids],
                timeout=600,
                progress_update_interval=5,
                should_update_metadata=True,
            )
            # job = await arq_redis.enqueue_job(
            #     "populate_keyword_data",
            #     document_id=brief_id,
            #     brief_keyword_ids=brief_keyword_ids,
            #     _job_id=populate_data_job_id,
            #     _queue_name=settings.WORKER_QUEUE_NAME,
            # )
        if result["status"] == "error":
            raise HTTPException(status_code=500, detail=result["message"])
    except Exception as e:
        logger.error(f"Error populating keyword data for brief {brief_id}: {e}")
        raise HTTPException(status_code=500)

    keywords = await crud_brief_keyword.get_by_brief_and_id_for_frontend(
        db,
        document_id=brief_id,
        brief_keyword_ids=brief_keyword_ids + skipped_brief_keyword_ids,
    )

    return keywords


def _render_prompt(prompt_name: str, ctx: dict[str, Any]) -> str:
    langfuse = get_langfuse_client()
    prompt = langfuse.get_prompt(prompt_name)
    return Template(prompt.get_langchain_prompt()).render(**ctx).strip()


@router.get("/{brief_id}/keyword_reasoning/{brief_keyword_id}")
async def get_keyword_reasoning(
    brief_id: int,
    brief_keyword_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    document_resource = await crud_document_resources.get_latest_by_type(
        db,
        document_id=brief_id,
        resource_type="keyword_reasonings",
    )

    if document_resource is None or document_resource.content is None:
        # No cache at all → generate fresh and return
        return await generate_keyword_reasoning(
            brief_id=brief_id,
            brief_keyword_id=brief_keyword_id,
            refresh=True,
            db=db,
            current_user=current_user,
            ai_service=ai_service,
        )

    ref_weights = await crud_briefs_v2.get_keyword_scoring_weights(
        db, brief_id=brief_id
    )
    cached_weights = document_resource.content.get("weights") or None
    cached_reasonings: dict[str, dict[str, Any]] = (
        document_resource.content.get("reasonings") or {}
    )

    # If weights changed, rebuild from scratch.
    if not cached_weights or cached_weights != ref_weights:
        return await generate_keyword_reasoning(
            brief_id=brief_id,
            brief_keyword_id=brief_keyword_id,
            refresh=True,
            ref_weights=ref_weights,
            db=db,
            current_user=current_user,
            ai_service=ai_service,
        )

    # If we don't have this keyword yet, just add it (keeping other reasonings).
    reasoning = cached_reasonings.get(str(brief_keyword_id))
    if reasoning is None:
        return await generate_keyword_reasoning(
            brief_id=brief_id,
            brief_keyword_id=brief_keyword_id,
            refresh=False,
            ref_weights=ref_weights,
            db=db,
            current_user=current_user,
            ai_service=ai_service,
        )

    # Cache hit 🎯
    return reasoning


@router.post("/{brief_id}/generate_keyword_reasoning/{brief_keyword_id}")
@observe(name="generate_keyword_reasoning", as_type="generation")
async def generate_keyword_reasoning(
    brief_id: int,
    brief_keyword_id: int,
    refresh: bool = False,
    ref_weights: list[float] | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    # 1) Validate base entities
    if (db_brief := await crud_briefs.get(db, id=brief_id)) is None:
        raise HTTPException(status_code=404, detail="Brief not found")

    db_brief_keyword = await crud_brief_keyword.get(db, id=brief_keyword_id)
    if db_brief_keyword is None:
        raise HTTPException(status_code=404, detail="BriefKeyword not found")

    # 2) Compute reference weights if not passed in
    if ref_weights is None:
        ref_weights = await crud_briefs_v2.get_keyword_scoring_weights(
            db, brief_id=brief_id
        )

    # 3) Load existing document_resource for this content_optimization
    document_resource = await crud_document_resources.get_latest_by_type(
        db,
        document_id=brief_id,
        resource_type="keyword_reasonings",
    )

    # We will build / modify this `doc_content` dict
    doc_content: dict[str, Any]

    if document_resource is None or document_resource.content is None or refresh:
        # Either no cache, or caller explicitly wants to refresh everything.
        doc_content = {
            "weights": ref_weights,
            "reasonings": {},  # empty; we’ll start refilling
        }
    else:
        # Start from existing content
        doc_content = deepcopy(document_resource.content)
        cached_weights = doc_content.get("weights") or []

        # If weights changed, invalidate all old reasonings
        if cached_weights != ref_weights:
            doc_content = {
                "weights": ref_weights,
                "reasonings": {},
            }
        else:
            # Make sure keys exist
            doc_content.setdefault("reasonings", {})

    # 4) Build prompt context for the AI
    language = (
        db_brief.language.value if isinstance(db_brief.language, LanguageEnum) else None
    )
    focus_keyword = db_brief.focus_keyword
    # Use the primary keyword intent for now
    db_primary_keyword = await crud_brief_keyword.get_brief_primary_keyword(
        db, document_id=brief_id
    )
    page_type = (
        await numerical_intent_to_letters(db_primary_keyword.intent)
        if db_primary_keyword and db_primary_keyword.intent
        else "Informational"
    )

    ctx = {
        "language": language or None,
        "focus_keyword": focus_keyword,
        "page_intent": ", ".join(page_type),
        "weights": ref_weights,
        "keyword": db_brief_keyword.keyword.keyword_text,
        "rankability_score": db_brief_keyword.rankability_score,
        "opportunity_score": db_brief_keyword.opportunity_score,
        "strategic_fit_score": db_brief_keyword.strategic_fit_score,
        "similarity": db_brief_keyword.cosine_similarity,
        "intent_labels": ", ".join(
            await numerical_intent_to_letters(db_brief_keyword.intent)
        ),
        "sv": db_brief_keyword.volume,
        "kd": db_brief_keyword.kd,
        "competitors_used": (
            sum(
                1
                for x in db_brief_keyword.competitor_usage.get("competitor_usage", [])
                if x > 0
            )
            if db_brief_keyword.competitor_usage
            else 0
        ),
        "usage_counts": db_brief_keyword.competitor_usage,
    }

    rendered_user = _render_prompt("keyword_reasonings/user", ctx)
    rendered_system = _render_prompt("keyword_reasonings/system", {})

    response = await ai_service.create_chat_completion(
        messages=[
            {"role": "user", "content": rendered_user},
            {"role": "system", "content": rendered_system},
        ]
    )
    if not response.choices or response.choices[0].message.content is None:
        raise HTTPException(status_code=500, detail="AI service returned no response")

    content = response.choices[0].message.content

    # Allow the model to wrap JSON in ``` blocks
    if content.startswith("```") and content.endswith("```"):
        content = "\n".join(content.split("\n")[1:-1])

    content_lines = [line for line in content.split("\n") if line.strip() != ""]
    # In this dict, even lines are keys, odd lines are values, create a dict like that
    reasoning = {
        content_lines[i]: content_lines[i + 1] for i in range(0, len(content_lines), 2)
    }

    # 5) Merge this reasoning into the cache
    reasonings: dict[str, Any] = doc_content.setdefault("reasonings", {})
    reasonings[str(brief_keyword_id)] = reasoning

    # Always keep weights in sync
    doc_content["weights"] = ref_weights

    # 6) Persist to DB: create or update
    if document_resource is None or document_resource.content is None:
        # Create a new row
        document_resource = await crud_document_resources.create(
            db,
            obj_in=DocumentResourceCreate(
                document_id=brief_id,
                resource_type="keyword_reasonings",
                content=doc_content,
            ),
        )
    else:
        # Update existing row
        document_resource = await crud_document_resources.update(
            db,
            db_obj=document_resource,
            obj_in=DocumentResourceUpdate(content=doc_content),
        )

    if document_resource is None or document_resource.content is None:
        raise HTTPException(
            status_code=500, detail="Failed to save generated keyword reasoning"
        )
    db_keyword_reasonings = document_resource.content
    db_reasonings: dict[str, dict[str, Any]] = (
        db_keyword_reasonings.get("reasonings") or {}
    )
    db_reasoning = db_reasonings.get(str(brief_keyword_id))

    # For this endpoint, return only this keyword’s reasoning
    return db_reasoning or {}
