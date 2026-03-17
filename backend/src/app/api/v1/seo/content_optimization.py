import datetime
import json
from collections.abc import Sequence
from copy import deepcopy
from typing import Any
from uuid import uuid4

from bs4 import BeautifulSoup
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi_limiter.depends import RateLimiter
from fastapi_mail import FastMail, MessageSchema, MessageType
from langfuse import observe, propagate_attributes
from loguru import logger
from sqlalchemy import String, and_, func, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.inspection import inspect as sa_inspect

from src.app.api.dependencies import (
    get_ai_service,
    get_content_rewrite_service,
    get_current_user,
    get_default_tenant,
    get_fast_mail,
    get_rag_service,
)
from src.app.api.utils import ensure_tenant_has_credits
from src.app.api.v1.seo.brief import (
    create_brief,
    get_brief_processing_status,
    process_brief,
)
from src.app.core.config import settings
from src.app.core.db.database import get_db
from src.app.core.utils.common import get_n_lexorank
from src.app.core.utils.html import (
    extract_og_metadata_from_content_analysis,
    extract_og_metadata_from_html,
    extract_plain_metadata_from_html,
    extract_twitter_metadata_from_html,
)
from src.app.core.utils.select_querying import apply_filters_select
from src.app.core.utils.streaming import (
    find_selection_span,
    mask_text,
)
from src.app.crud import (
    crud_brief_keyword,
    crud_briefs,
    crud_content_optimization,
    crud_document_resources,
    crud_page_content,
    crud_tenant_spending_events,
    crud_tenants,
)
from src.app.crud.competitor_analysis import (
    get_competitor_analysis,
    get_competitor_questions,
)
from src.app.crud.keyword import numerical_intent_to_letters
from src.app.models.enums import (
    DocumentType,
    GenerateOperation,
    LanguageEnum,
    MetadataType,
    RewriteOperation,
    SpendingOperation,
)
from src.app.models.seo import (
    Brief,
    ContentOptimization,
    DocumentRelation,
    EditablePageContent,
)
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User
from src.app.schemas.content_optimization import (
    ContentOptimizationCreate,
    ContentOptimizationInDB,
    ContentOptimizationListResponse,
    ContentOptimizationResponse,
    ContentOptimizationUpdate,
    GenerateRequest,
    MultiPageContentCreate,
    MultiPageContentUpdate,
    MultiRewriteRequest,
    PageContentBatchRequest,
    PageContentCreate,
    PageContentResponse,
    PageContentUpdate,
    PageMetadataResponse,
    PageMetadataUpdate,
    ReplaceRangeRequest,
    RewriteMetadataRequest,
    RewriteRequest,
)
from src.app.schemas.document_resource import (
    DocumentResourceCreate,
    DocumentResourceUpdate,
)
from src.app.schemas.mail import ShareRequest
from src.app.schemas.seo import TenantSpendingEventCreateDB
from src.app.services.ai_service import AIService
from src.app.services.content_optimization_helpers import (
    MAX_CONTEXT_NEIGHBOR_CHARS,
    SECTION_DIVIDER,
    compute_target_length,
    make_not_found_stream,
    prepare_rewrite_selection,
    render_prompt,
    take_left_context,
    take_right_context,
    trim_context,
)
from src.app.services.content_optimization_service import (
    ContentRewriteService,
    StreamMode,
)
from src.app.services.rag_service import RAGService

router = APIRouter(tags=["content_optimization"])


@router.get("", response_model=ContentOptimizationListResponse)
async def get_content_optimizations(
    request: Request,
    tenant_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> ContentOptimizationListResponse:
    base_q = (
        select(ContentOptimization)
        .outerjoin(User, ContentOptimization.created_by_id == User.id)
        .where(ContentOptimization.is_deleted.is_(False))
    )

    if not current_user.is_superuser:
        base_q = base_q.join(TenantUser, ContentOptimization.tenant_id == TenantUser.tenant_id).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    # Join to Brief through DocumentRelation
    base_q = base_q.join(
        DocumentRelation,
        and_(
            DocumentRelation.source_document_id == ContentOptimization.id,
            DocumentRelation.relation_type == DocumentType.BRIEF,
            DocumentRelation.is_deleted.is_(False),
        ),
    ).join(Brief, Brief.id == DocumentRelation.target_document_id)

    if search:
        search = search.strip()
        if search:
            base_q = base_q.outerjoin(
                TrackedPage, TrackedPage.document_id == Brief.id
            ).where(
                sa_cast(ContentOptimization.id, String).like(f"{search}%")
                | Brief.title.ilike(f"%{search}%")
                | Brief.description.ilike(f"%{search}%")
                | Brief.focus_keyword.ilike(f"%{search}%")
                | TrackedPage.main_url.ilike(f"%{search}%")
            )

    base_q = apply_filters_select(
        base_q,
        ContentOptimization,
        request.query_params,
        reserved_keys={
            "order_by",
            "limit",
            "skip",
            "offset",
            "page",
            "size",
            "search",
            "language",
            "country",
        },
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
            "project_id",
            "search",
            "status",
        },
    )

    total_stmt = base_q.with_only_columns(func.count()).order_by(None)
    total: int = (await db.scalar(total_stmt)) or 0

    list_stmt = base_q.order_by(ContentOptimization.created_at.desc()).offset(skip).limit(limit)

    items = [ContentOptimizationResponse.model_validate(i) for i in (await db.execute(list_stmt)).scalars().all()]
    return ContentOptimizationListResponse(items=items, skip=skip, limit=limit, total=total)


@router.post(
    "",
    response_model=ContentOptimizationInDB,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RateLimiter(times=15, seconds=60))],
)
@observe(name="create_content_optimization")
async def create_content_optimization(
    content_optimization: ContentOptimizationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimization:
    """Create a new Content Optimization for a tenant."""
    brief: Brief | None

    if content_optimization.brief is not None:
        if (
            brief := await create_brief(content_optimization.brief, db, current_user)
        ) is None:
            raise HTTPException(status_code=500, detail="Failed to create brief")
    else:
        if (
            brief := await crud_briefs.get(db, id=content_optimization.brief_id)
        ) is None:
            raise HTTPException(status_code=404, detail="Brief not found")

        if brief.status != "completed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Content Optimization can only be created for completed briefs",
            )

    selected_tenant_id = content_optimization.tenant_id or brief.tenant_id

    tenant_id: int | None

    if selected_tenant_id and current_user.is_superuser:
        # Superuser is allowed to create a content optimization for any tenant
        tenant_id = selected_tenant_id
    elif selected_tenant_id:
        # Verify if user is associated with the provided tenant
        stmt_tu = (
            select(TenantUser)
            .where(
                TenantUser.user_id == current_user.id,
                TenantUser.tenant_id == selected_tenant_id,
                TenantUser.is_deleted.is_(False),
            )
            .limit(1)
        )  # to be sure: limit to 1
        tenant_user = (await db.execute(stmt_tu)).scalar_one_or_none()
        tenant_id = tenant_user.tenant_id if tenant_user else None
    else:
        # Get the single associated tenant from user
        stmt_tu = (
            select(TenantUser)
            .where(
                TenantUser.user_id == current_user.id, TenantUser.is_deleted.is_(False)
            )
            .limit(1)
        )  # to be sure: limit to 1
        tenant_user = (await db.execute(stmt_tu)).scalar_one_or_none()
        tenant_id = tenant_user.tenant_id if tenant_user else None

    # Raise an error if user is not associated with any tenant
    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tenant with id {tenant_id} not found or not associated with user!",
        )

    # Get the data without tenant_id
    content_optimization_data = content_optimization.model_dump(
        exclude={"tenant_id", "created_by_id", "brief_id", "brief"}
    )

    # Create internal content optimization object with required fields
    content_optimization_db = ContentOptimizationCreate(
        **content_optimization_data,
        created_by_id=current_user.id,
        tenant_id=tenant_id,
        brief_id=brief.id,
    )

    # Create the content optimization
    db_content_opt = await crud_content_optimization.create(
        db, obj_in=content_optimization_db
    )
    # Fix logging of db_content_opt
    logger.info(
        f"Created content optimization for tenant {tenant_id} with id {db_content_opt.id}"
    )
    return db_content_opt


@router.get(
    "/{content_optimization_id}/process", response_model=ContentOptimizationResponse
)
@observe(name="process_content_optimization")
async def process_content_optimization(
    content_optimization_id: int,
    request: Request,
    force: bool = False,  # Add force parameter with default False
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimizationResponse:
    """Get a specific content optimization by ID."""
    if (
        db_content_optimization := await crud_content_optimization.get(
            db, id=content_optimization_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    if (
        db_content_optimization.brief_id is None
        or db_content_optimization.brief is None
    ):
        raise HTTPException(
            status_code=400,
            detail="Content optimization has no associated brief to process",
        )

    metadata = {
        "tenant_id": str(db_content_optimization.tenant_id),
    }
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata=metadata,
        trace_name="process_content_optimization"
    ):

        if (
            not db_content_optimization.brief.display
            and db_content_optimization.brief.status == "initialized"
        ):
            _ = await process_brief(
                db_content_optimization.brief_id,
                request=request,
                force=force,
                db=db,
                brief=db_content_optimization.brief,
            )
        else:
            db_content_optimization = await crud_content_optimization.initialize_from_brief(
                db=db, db_obj=db_content_optimization
            )

        return ContentOptimizationResponse.model_validate(db_content_optimization)


@router.get(
    "/{content_optimization_id}/processing-status", response_model=dict[str, Any]
)
async def get_content_optimization_processing_status(
    content_optimization_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get detailed processing status for content optimization."""
    if (
        (
            db_content_optimization := await crud_content_optimization.get(
                db, id=content_optimization_id
            )
        )
        is None
        or db_content_optimization.brief is None
        or db_content_optimization.brief_id is None
    ):
        raise HTTPException(status_code=404, detail="Content optimization not found")

    if db_content_optimization.brief.status in [
        "draft",
        "completed",
    ] and db_content_optimization.status in ["draft", "completed"]:
        return {"status": "completed"}

    if db_content_optimization.brief.status not in ["draft", "completed"]:
        brief_processing_status = await get_brief_processing_status(
            db_content_optimization.brief_id,
            request=request,
            db=db,
            brief=db_content_optimization.brief,
        )
        brief_processing_status.update(
            {"content_optimization_id": db_content_optimization.id}
        )
        if brief_processing_status.get("status") == "completed":
            db_content_optimization = (
                await crud_content_optimization.initialize_from_brief(
                    db=db, db_obj=db_content_optimization
                )
            )
            return {
                "brief_id": db_content_optimization.brief_id,
                "content_optimization_id": db_content_optimization.id,
                "status": "completed",
                "progress": 100.0,
                "current_task": "initialize_page_contents",
                "errors": [],
            }

        return brief_processing_status
    db_content_optimization = await crud_content_optimization.initialize_from_brief(
        db=db, db_obj=db_content_optimization
    )
    return {
        "brief_id": db_content_optimization.brief_id,
        "content_optimization_id": db_content_optimization.id,
        "status": "completed",
        "progress": 100.0,
        "current_task": "initialize_page_contents",
        "errors": [],
    }


@router.get("/{content_optimization_id}", response_model=ContentOptimizationResponse)
async def get_content_optimization(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimizationResponse:
    """Get a specific content optimization by ID."""
    if (db_content_optimization := await crud_content_optimization.get(db, id=content_optimization_id)) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    return ContentOptimizationResponse.model_validate(db_content_optimization)


@router.put("/{content_optimization_id}", response_model=ContentOptimizationInDB)
async def update_content_optimization(
    content_optimization_id: int,
    content_optimization: ContentOptimizationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimization:
    """Update a specific content_optimization."""
    if (db_content_opt := await crud_content_optimization.get(db, id=content_optimization_id)) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    try:
        updated_content_optimization = await crud_content_optimization.update(
            db, db_obj=db_content_opt, obj_in=content_optimization
        )
        return updated_content_optimization
    except Exception as e:
        logger.error(f"Error updating content optimization {content_optimization_id}: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.delete("/{content_optimization_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_content_optimization(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a content_optimization."""

    db_content_opt = await crud_content_optimization.delete(db, id=content_optimization_id)
    if db_content_opt is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")
    logger.info(f"Deleted content optimization with ID {content_optimization_id}")
    return


@router.get("/{content_optimization_id}/metadata", response_model=PageMetadataResponse)
async def get_content_optimization_metadata(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageMetadataResponse:
    """Get the metadata of given content optimization by ID."""

    if (db_content_optimization := await crud_content_optimization.get(db, id=content_optimization_id)) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    # If both are already stored on the model, return them directly
    db_title = db_content_optimization.meta_title
    db_description = db_content_optimization.meta_description
    if db_title and db_description:
        return PageMetadataResponse(title=db_title, description=db_description)

    # Need to compute fallbacks
    if (db_page_snapshot := db_content_optimization.page_snapshot) is None:
        raise HTTPException(
            status_code=404,
            detail="Page snapshot not found for this content optimization",
        )

    title: str | None = db_title
    description: str | None = db_description

    raw_html = db_page_snapshot.raw_html
    soup = None

    # ---- 1) Plain HTML first -------------------------------------------------
    if (title is None or description is None) and raw_html is not None:
        soup = BeautifulSoup(raw_html, "html.parser")
        plain_title, plain_description = extract_plain_metadata_from_html(soup)
        title = title or (plain_title or None)
        description = description or (plain_description or None)

    # ---- 2) OG from structured content analysis ------------------------------
    if title is None or description is None:
        content_analysis = db_page_snapshot.content_analysis
        if content_analysis is not None:
            og_ca_title, og_ca_description = extract_og_metadata_from_content_analysis(
                content_analysis
            )
            title = title or (og_ca_title or None)
            description = description or (og_ca_description or None)

    # ---- 3) OG from raw HTML --------------------------------------------------
    if (title is None or description is None) and raw_html is not None:
        # Reuse soup if we already parsed it
        soup = soup or BeautifulSoup(raw_html, "html.parser")
        og_title, og_description = extract_og_metadata_from_html(soup)
        title = title or (og_title or None)
        description = description or (og_description or None)

    # ---- 4) Twitter from raw HTML --------------------------------------------------
    if (title is None or description is None) and raw_html is not None:
        # Reuse soup if we already parsed it
        soup = soup or BeautifulSoup(raw_html, "html.parser")
        twitter_title, twitter_description = extract_twitter_metadata_from_html(soup)
        title = title or (twitter_title or None)
        description = description or (twitter_description or None)

    # Normalize empty strings to None
    title = title if title != "" else None
    description = description if description != "" else None

    # If we still have nothing, surface the most helpful 404
    if not (title or description):
        content_analysis = getattr(db_page_snapshot, "content_analysis", None)
        if raw_html is None and content_analysis is None:
            raise HTTPException(
                status_code=404,
                detail="Raw HTML and content analysis not found for this page snapshot",
            )
        if raw_html is None:
            raise HTTPException(
                status_code=404,
                detail="Raw HTML not found for this page snapshot",
            )
        if content_analysis is None:
            raise HTTPException(
                status_code=404,
                detail="Content analysis not found for this page snapshot",
            )
        # Fallback generic message if everything existed but yielded no values
        raise HTTPException(
            status_code=404,
            detail="Metadata not found for this page snapshot",
        )
    # Cache the computed values back to the DB for next time
    db_content_optimization.meta_title = title
    db_content_optimization.meta_description = description
    db.add(db_content_optimization)
    await db.commit()
    await db.refresh(db_content_optimization)

    return PageMetadataResponse(title=title, description=description)


@router.put("/{content_optimization_id}/metadata", response_model=PageMetadataResponse)
async def update_content_optimization_metadata(
    content_optimization_id: int,
    metadata: PageMetadataUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageMetadataResponse:

    if (
        db_content_optimization := await crud_content_optimization.get(
            db, id=content_optimization_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    if metadata.title is not None:
        db_content_optimization.meta_title = metadata.title
    if metadata.description is not None:
        db_content_optimization.meta_description = metadata.description

    if metadata.title is not None or metadata.description is not None:
        db_content_optimization.updated_at = datetime.datetime.now(datetime.UTC)

    await db.commit()
    await db.refresh(db_content_optimization)

    return await get_content_optimization_metadata(
        db_content_optimization.id, db, current_user
    )


@router.post(
    "/{content_optimization_id}/metadata/restore", response_model=PageMetadataResponse
)
async def restore_content_optimization_metadata(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageMetadataResponse:

    if (
        db_content_optimization := await crud_content_optimization.get(
            db, id=content_optimization_id
        )
    ) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    db_content_optimization.meta_title = None
    db_content_optimization.meta_description = None

    await db.commit()
    await db.refresh(db_content_optimization)

    return await get_content_optimization_metadata(
        db_content_optimization.id, db, current_user
    )


@router.get("/{content_optimization_id}/page_contents", response_model=list[PageContentResponse])
async def get_page_contents(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Sequence[EditablePageContent]:
    """Get the page content of given content optimization by ID."""
    result = await db.execute(
        select(ContentOptimization).where(
            ContentOptimization.id == content_optimization_id, ContentOptimization.is_deleted.is_(False)
        )
    )
    if not (content_optimization := result.scalar_one_or_none()):
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    page_contents = await crud_page_content.get_by_document(
        db=db, document_id=content_optimization.id
    )

    return page_contents


@router.post(
    "/{content_optimization_id}/page_contents/create-multi",
    response_model=list[PageContentResponse],
)
async def create_page_contents(
    content_optimization_id: int,
    batch_request: MultiPageContentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Sequence[EditablePageContent]:
    """Create multiple page contents for the given content optimization."""
    try:
        db_page_contents = await crud_page_content.multi_create(
            db=db, obj_in=batch_request, content_optimization_id=content_optimization_id
        )

        logger.info(
            f"Created page contents with IDs {[pc.id for pc in db_page_contents]}"
        )
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page content with this position already exists in this snapshot",
        )
    return db_page_contents


@router.post(
    "/{content_optimization_id}/page_contents/update-multi",
    response_model=list[PageContentResponse],
)
async def update_page_contents(
    content_optimization_id: int,
    batch_request: MultiPageContentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Sequence[EditablePageContent]:
    # 0) Basic input guard
    if not batch_request.page_contents:
        raise HTTPException(status_code=400, detail="No page contents provided")

    requested_ids = [pc.id for pc in batch_request.page_contents]

    # 1) Fetch all requested items
    db_page_contents = await crud_page_content.multi_get(db, db_ids=requested_ids)

    # 2) Ensure we found all of them (and in case multi_get preserves order, we still validate)
    if not db_page_contents:
        raise HTTPException(status_code=404, detail="PageContent not found")

    found_ids = {pc.id for pc in db_page_contents}
    missing = [pid for pid in requested_ids if pid not in found_ids]
    if missing:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Some PageContent items were not found",
                "missing_ids": missing,
            },
        )

    # 3) Belonging check: fail if any item is under a different ContentOptimization
    if any(pc.document_id != content_optimization_id for pc in db_page_contents):
        raise HTTPException(
            status_code=400,
            detail="One or more PageContents do not belong to the specified ContentOptimization",
        )

    try:
        # 5) Perform the multi-update (your multi_update strips 'id' before calling single update)
        updated_page_contents = await crud_page_content.multi_update(
            db=db,
            db_objs=db_page_contents,
            obj_ins=batch_request.page_contents,
        )
    except IntegrityError:
        # e.g., unique constraint on position inside a snapshot
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Page content with this position already exists in this snapshot",
        )
    except ValueError as e:
        # e.g., alignment/ID mismatch raised by multi_update
        raise HTTPException(status_code=400, detail=str(e))

    # 6) Return in the same order as the request (your multi_update already aligns by id)
    # If your response model uses Pydantic with orm_mode=True, returning ORM objects is fine.
    # Otherwise, map to PageContentResponse.from_orm(...) or a serializer.
    return updated_page_contents


@router.post(
    "/{content_optimization_id}/page_contents/delete-multi",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_page_contents(
    content_optimization_id: int,
    batch_request: PageContentBatchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a soft-deleted page content of given content optimization by ID."""
    _ = await crud_page_content.multi_delete(
        db=db, db_ids=batch_request.page_content_ids
    )

    logger.info(f"Deleted page contents with IDs {batch_request.page_content_ids}")

    return


@router.post(
    "/{content_optimization_id}/page_contents/restore-multi",
    response_model=list[PageContentResponse],
)
async def restore_page_contents(
    content_optimization_id: int,
    batch_request: PageContentBatchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[EditablePageContent]:
    """Restore a soft-deleted page content of given content optimization by ID."""
    db_page_contents = await crud_page_content.multi_restore(
        db=db, db_ids=batch_request.page_content_ids
    )

    return list(db_page_contents)


@router.post(
    "/{content_optimization_id}/page_contents/replace-multi",
    response_model=list[PageContentResponse],
)
async def replace_page_contents_range(
    content_optimization_id: int,
    req: ReplaceRangeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[EditablePageContent]:
    if not req.page_content_ids:
        if req.replacements:
            raise HTTPException(
                status_code=400,
                detail="page_content_ids cannot be empty when providing replacements",
            )
        return []

    async def _do_once() -> list[EditablePageContent]:
        # 1) Load selection
        db_objs = await crud_page_content.multi_get(db, db_ids=req.page_content_ids)
        doc_ids = {o.document_id for o in db_objs}
        if len(doc_ids) != 1 or doc_ids.pop() != content_optimization_id:
            raise HTTPException(
                status_code=400,
                detail="All rows must belong to the specified ContentOptimization",
            )

        # sort by document order (not by the incoming IDs)
        db_objs_sorted = sorted(db_objs, key=lambda o: o.position)
        first_obj, last_obj = db_objs_sorted[0], db_objs_sorted[-1]

        # 2) Contiguity check (no other rows between first/last)
        in_range_count = await db.scalar(
            select(func.count(EditablePageContent.id)).where(
                EditablePageContent.document_id == content_optimization_id,
                EditablePageContent.is_deleted.is_(False),
                EditablePageContent.position >= first_obj.position,
                EditablePageContent.position <= last_obj.position,
            )
        )
        if in_range_count != len(db_objs_sorted):
            raise HTTPException(
                status_code=400,
                detail="page_content_ids must form a contiguous block in the document",
            )

        # 3) External neighbors
        prev_pos = await db.scalar(
            select(EditablePageContent.position)
            .where(
                EditablePageContent.document_id == content_optimization_id,
                EditablePageContent.is_deleted.is_(False),
                EditablePageContent.position < first_obj.position,
            )
            .order_by(EditablePageContent.position.desc())
            .limit(1)
        )
        next_pos = await db.scalar(
            select(EditablePageContent.position)
            .where(
                EditablePageContent.document_id == content_optimization_id,
                EditablePageContent.is_deleted.is_(False),
                EditablePageContent.position > last_obj.position,
            )
            .order_by(EditablePageContent.position.asc())
            .limit(1)
        )

        # 3a) Optional concurrency detection
        if req.prev_position is not None and req.prev_position != prev_pos:
            raise HTTPException(
                status_code=409,
                detail={
                    "conflict": "prev_neighbor_changed",
                    "server_prev": prev_pos,
                    "client_prev_hint": req.prev_position,
                },
            )
        if req.next_position is not None and req.next_position != next_pos:
            raise HTTPException(
                status_code=409,
                detail={
                    "conflict": "next_neighbor_changed",
                    "server_next": next_pos,
                    "client_next_hint": req.next_position,
                },
            )

        # 4) Final ranks for the *new* block
        n = len(req.replacements)
        final_ranks = get_n_lexorank(prev_pos, next_pos, n) if n > 0 else []

        # 5) PARK the originals with unique sentinel positions (no collisions)
        #    Do NOT try to park "left of prev" or "right of next"—that can collide with others.
        nonce = uuid4().hex[:8]
        now = datetime.datetime.now(datetime.UTC)

        # Make sure the temporary strings fit your column length; keep them compact.
        for idx, obj in enumerate(db_objs_sorted):
            tmp_pos = f"{obj.position}~{obj.id}~{nonce}"
            # Guaranteed unique within (document_id, position) because it includes the row id + random suffix.
            await crud_page_content.update(
                db=db, db_obj=obj, obj_in={"position": tmp_pos, "updated_at": now}
            )
        await db.flush()  # realize parking before assigning finals

        # 6) Update first k in place; create extras; delete leftovers
        m = len(db_objs_sorted)
        k = min(m, n)

        allowed_cols = {
            c.key for c in sa_inspect(EditablePageContent).mapper.column_attrs
        } - {
            "id",
            "document_id",
            "snapshot_id",
            "position",
            "created_at",
            "updated_at",
            "is_deleted",
        }

        # 6a) Update first k (preserve IDs)
        for i in range(k):
            db_obj = db_objs_sorted[i]
            repl = req.replacements[i]
            data = {
                k: v
                for k, v in repl.model_dump(exclude_unset=True).items()
                if k in allowed_cols
            }
            data["position"] = final_ranks[i]
            data["updated_at"] = now
            await crud_page_content.update(db=db, db_obj=db_obj, obj_in=data)

        # 6b) Create extras if n > m
        created: list[EditablePageContent] = []
        if n > m:
            for i in range(m, n):
                repl = req.replacements[i]
                payload = {
                    k: v
                    for k, v in repl.model_dump(exclude_unset=True).items()
                    if k in allowed_cols
                }
                new_row = EditablePageContent(
                    **payload,
                    document_id=content_optimization_id,
                    position=final_ranks[i],
                    is_deleted=False,
                    created_at=now,
                    updated_at=now,
                )
                db.add(new_row)
                created.append(new_row)

        # 6c) Soft delete leftovers if n < m
        if n < m:
            leftover_ids = [o.id for o in db_objs_sorted[n:]]
            await crud_page_content.multi_delete(db=db, db_ids=leftover_ids)

        await db.commit()

        # 7) Return the fresh block ordered by the final ranks we just assigned
        if n == 0:
            return []
        result = await db.execute(
            select(EditablePageContent).where(
                EditablePageContent.document_id == content_optimization_id,
                EditablePageContent.is_deleted.is_(False),
                EditablePageContent.position.in_(final_ranks),
            )
        )
        items = result.scalars().all()
        # Keep client-visible order equal to `replacements` order
        order = {rank: i for i, rank in enumerate(final_ranks)}
        return sorted(items, key=lambda o: order[o.position])

    # One optimistic retry in case of a concurrent edit racing with us
    for attempt in range(2):
        try:
            return await _do_once()
        except IntegrityError:
            await db.rollback()
            if attempt == 0:
                # Recompute neighbors and try once more
                continue
            raise HTTPException(
                status_code=409,
                detail="Concurrent modification detected; please retry the operation",
            )
    return []  # unreachable


@router.get("/{content_optimization_id}/page_contents/{page_content_id}", response_model=PageContentResponse)
async def get_page_content(
    content_optimization_id: int,
    page_content_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EditablePageContent:
    """Get the page content of given content optimization by ID."""
    # TODO: Maybe add access control here to ensure user can see this page content

    if (db_page_content := await crud_page_content.get(db, id=page_content_id)) is None:
        raise HTTPException(status_code=404, detail="PageContent not found")

    return db_page_content


@router.post("/{content_optimization_id}/page_contents", response_model=PageContentResponse)
async def create_page_content(
    content_optimization_id: int,
    page_content: PageContentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EditablePageContent:
    """Create a new page content for the given content optimization."""
    # TODO: Maybe add access control here to ensure user can create this page content

    page_content.content_optimization_id = content_optimization_id

    try:
        db_page_content = await crud_page_content.create(db, obj_in=page_content)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page content with this position already exists in this snapshot",
        )
    return db_page_content


@router.put("/{content_optimization_id}/page_contents/{page_content_id}", response_model=PageContentResponse)
async def update_page_content(
    content_optimization_id: int,
    page_content: PageContentUpdate,
    page_content_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EditablePageContent:
    """Get the page content of given content optimization by ID."""
    # TODO: Maybe add access control here to ensure user can create this page content

    if (db_page_content := await crud_page_content.get(db, id=page_content_id)) is None:
        raise HTTPException(status_code=404, detail="PageContent not found")

    try:
        updated_page_content = await crud_page_content.update(db=db, db_obj=db_page_content, obj_in=page_content)
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page content with this position already exists in this snapshot",
        )

    return updated_page_content


@router.delete("/{content_optimization_id}/page_contents/{page_content_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_page_content(
    content_optimization_id: int,
    page_content_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete the page content of given content optimization by ID."""
    # TODO: Maybe add access control here to ensure user can delete this page content

    db_page_content = await crud_page_content.delete(db, id=page_content_id)
    if db_page_content is None:
        raise HTTPException(status_code=404, detail="PageContent not found")
    logger.info(f"Deleted page content with ID {page_content_id} for content optimization {content_optimization_id}")
    return


@router.post(
    "/{content_optimization_id}/page_contents/{page_content_id}/restore",
    response_model=PageContentResponse,
)
async def restore_page_content(
    content_optimization_id: int,
    page_content_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EditablePageContent:
    """Restore a soft-deleted page content of given content optimization by ID."""
    db_page_content = await crud_page_content.restore(db=db, db_id=page_content_id)

    return db_page_content


@router.post("/{content_optimization_id}/page_contents/{page_content_id}/rewrite")
@observe(name="rewrite_page_content", as_type="generation")
async def rewrite_page_content(
    rewrite_request: RewriteRequest,
    content_optimization_id: int,
    page_content_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    content_service: ContentRewriteService = Depends(get_content_rewrite_service),
    rag_service: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    metadata = {
        "tenant_id": str(db_content_optimization.tenant_id),
    }
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata=metadata,
    ):
        # Load page content
        db_page_content = await crud_page_content.get(db, id=page_content_id)
        if db_page_content is None:
            raise HTTPException(status_code=404, detail="PageContent not found")

        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_RW,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=db_content_optimization.id,
                amount=settings.COST_PER_CONT_OPT_RW,
                operation=SpendingOperation.CONT_OPT_RW,
            ),
        )

        above_page_contents, below_page_contents = await crud_page_content.get_above_below(
            db, db_obj=db_page_content, n=10
        )

        current_heading_content, next_heading_content = (
            await crud_page_content.get_above_below(
                db, db_obj=db_page_content, n=1, section_type="Heading"
            )
        )
        current_heading = (
            current_heading_content[0].content if current_heading_content else None
        )
        next_heading = next_heading_content[0].content if next_heading_content else None

        current_section: str = (
            rewrite_request.current_content
            if rewrite_request.current_content is not None
            else (db_page_content.content or "")
        )
        selection: str = rewrite_request.selection
        selection, sel_start, sel_end = prepare_rewrite_selection(
            selection=selection,
            current_section=current_section,
            operation=rewrite_request.operation,
            selection_start=rewrite_request.selection_start,
            selection_end=rewrite_request.selection_end,
        )
        if sel_start is None or sel_end is None:
            meta = {
                "reason": "selection_not_found",
                "operation": rewrite_request.operation.value,
            }
            return StreamingResponse(
                make_not_found_stream(meta),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        pre = current_section[:sel_start]
        post = current_section[sel_end:]

        # Constraints
        section_type = getattr(db_page_content, "type", None) or "Paragraph"
        target_length = compute_target_length(
            rewrite_request.operation, section_type, len(selection)
        )
        language = (
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )

        # Context
        prev_section = "\n".join(
            page_content.content for page_content in above_page_contents
        )
        next_section = "\n".join(
            page_content.content for page_content in below_page_contents
        )
        prev_short = take_left_context(prev_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        next_short = take_right_context(next_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        try:
            rag_context = "\n\n".join(
                f"score: {knowledge['score']}\ntext: {knowledge['text']}"
                for knowledge in await rag_service.retrieve(
                    current_section, content_service.ai_service
                )
            )

        except Exception as e:
            logger.error(f"Error retrieving RAG context: {str(e)}")
            rag_context = None

        # Mask protected spans in selection
        masked_selection, mask_map = mask_text(selection)

        # Prompt context
        focus_keyword = db_content_optimization.focus_keyword
        ctx = {
            "operation": (
                rewrite_request.operation.value if rewrite_request.operation else ""
            ),
            "keywords": (
                ", ".join(rewrite_request.keywords) if rewrite_request.keywords else None
            ),
            "target_length": target_length,
            "language": language or None,
            "extra_prompt": (
                (rewrite_request.prompt or "")
                if rewrite_request.operation == RewriteOperation.CUSTOM
                else ""
            ),
            "selection": selection,
            "prev_short": prev_short,
            "next_short": next_short,
            "pre": pre[-MAX_CONTEXT_NEIGHBOR_CHARS:],
            "post": post[:MAX_CONTEXT_NEIGHBOR_CHARS],
            "masked_selection": masked_selection,
            "section_type": section_type,
            "rag_context": rag_context,
            "focus_keyword": focus_keyword,
            "current_heading": current_heading,
            "next_heading": next_heading,
        }
        rendered_user = render_prompt("rewrite/user", ctx)

    return StreamingResponse(
        content_service.create_sse_stream(
            mode=StreamMode.REWRITE,
            request_obj=rewrite_request,
            rendered_user=rendered_user,
            selection=selection,
            current_section=current_section,
            sel_start=sel_start,
            sel_end=sel_end,
            section_type=section_type,
            mask_map=mask_map,
            content_optimization_id=content_optimization_id,
            page_content_id=page_content_id,
            full_replace_on_generate=False,
            disconnect_check=request.is_disconnected,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{content_optimization_id}/page_contents/rewrite-multi")
@observe(name="rewrite_multi_page_content", as_type="generation")
async def rewrite_multi_page_content(
    multi_rewrite_request: MultiRewriteRequest,
    content_optimization_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    content_service: ContentRewriteService = Depends(get_content_rewrite_service),
    rag_service: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    page_contents = multi_rewrite_request.page_contents
    # Load page content
    db_page_contents = await crud_page_content.multi_get(
        db, db_ids=[pc.id for pc in page_contents]
    )
    if len(db_page_contents) != len(page_contents) or not all(db_page_contents):
        raise HTTPException(status_code=404, detail="PageContents not found")

    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    metadata = {
        "tenant_id": str(db_content_optimization.tenant_id),
    }
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata=metadata,
    ):
        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_RW_MULTI,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=content_optimization_id,
                amount=settings.COST_PER_CONT_OPT_RW_MULTI,
                operation=SpendingOperation.CONT_OPT_RW_MULTI,
            ),
        )

        above_page_contents, below_page_contents = (
            await crud_page_content.get_above_below_by_position(
                db,
                document_id=db_content_optimization.id,
                prev_position=db_page_contents[0].position,
                next_position=db_page_contents[-1].position,
                n=10,
            )
        )

        pre = ""
        post = ""
        current_section = ""
        selection = ""
        section_type = ""
        sel_start = 0
        sel_end = 0

        for idx, (p_content, db_p_content) in enumerate(
            zip(page_contents, db_page_contents)
        ):

            c_current_section: str = (
                p_content.current_content
                if p_content.current_content is not None
                else (db_p_content.content or "")
            )
            c_selection: str = p_content.selection
            c_selection, c_sel_start, c_sel_end = prepare_rewrite_selection(
                selection=c_selection,
                current_section=c_current_section,
                operation=multi_rewrite_request.operation,
                selection_start=p_content.selection_start,
                selection_end=p_content.selection_end,
            )
            if c_sel_start is None or c_sel_end is None:
                meta = {
                    "reason": "selection_not_found",
                    "operation": multi_rewrite_request.operation.value,
                }
                return StreamingResponse(
                    make_not_found_stream(meta),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "X-Accel-Buffering": "no",
                    },
                )

            c_pre = c_current_section[:c_sel_start]
            c_post = c_current_section[c_sel_end:]

            # Build whole selection range
            if c_sel_start:
                pre = c_pre
                sel_start = c_sel_start
            elif c_sel_end < len(c_current_section):
                post = c_post

            sel_end += (
                c_sel_end
                if idx == len(page_contents) or idx == 0
                else c_sel_end + len(SECTION_DIVIDER)
            )

            selection += c_selection + SECTION_DIVIDER
            current_section += c_current_section + SECTION_DIVIDER

            # Constraints
            c_section_type = getattr(db_p_content, "type", None) or "Paragraph"
            section_type += c_section_type + ", "

            target_length = compute_target_length(
                multi_rewrite_request.operation, c_section_type, len(c_selection)
            )
        selection = selection.rstrip(SECTION_DIVIDER)
        current_section = current_section.rstrip(SECTION_DIVIDER)
        section_type = section_type.rstrip(", ")

        language = (
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )

        # Context
        prev_section = "\n".join(
            page_content.content for page_content in above_page_contents
        )
        next_section = "\n".join(
            page_content.content for page_content in below_page_contents
        )
        prev_short = take_left_context(prev_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        next_short = take_right_context(next_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        try:
            rag_context = "\n\n".join(
                f"score: {knowledge['score']}\ntext: {knowledge['text']}"
                for knowledge in await rag_service.retrieve(
                    current_section, content_service.ai_service
                )
            )

        except Exception as e:
            logger.error(f"Error retrieving RAG context: {str(e)}")
            rag_context = None

        # Mask protected spans in selection
        masked_selection, mask_map = mask_text(selection)

        # Prompt context
        focus_keyword = db_content_optimization.focus_keyword
        ctx = {
            "operation": (
                multi_rewrite_request.operation.value
                if multi_rewrite_request.operation
                else ""
            ),
            "keywords": (
                ", ".join(multi_rewrite_request.keywords)
                if multi_rewrite_request.keywords
                else None
            ),
            "target_length": target_length,
            "language": language or None,
            "extra_prompt": (
                (multi_rewrite_request.prompt or "")
                if multi_rewrite_request.operation == RewriteOperation.CUSTOM
                else ""
            ),
            "selection": selection,
            "prev_short": prev_short,
            "next_short": next_short,
            "pre": pre[-MAX_CONTEXT_NEIGHBOR_CHARS:],
            "post": post[:MAX_CONTEXT_NEIGHBOR_CHARS],
            "masked_selection": masked_selection,
            "section_type": section_type,
            "rag_context": rag_context,
            "focus_keyword": focus_keyword,
        }
        rendered_user = render_prompt("rewrite/user", ctx)

        return StreamingResponse(
            content_service.create_sse_stream(
                mode=StreamMode.REWRITE,
                request_obj=multi_rewrite_request,
                rendered_user=rendered_user,
                selection=selection,
                current_section=current_section,
                sel_start=sel_start,
                sel_end=sel_end,
                section_type=section_type,
                mask_map=mask_map,
                content_optimization_id=content_optimization_id,
                page_content_id=[db_pc.id for db_pc in db_page_contents],
                full_replace_on_generate=False,
                disconnect_check=request.is_disconnected,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )


@router.post("/{content_optimization_id}/metadata/rewrite")
@observe(name="rewrite_metadata", as_type="generation")
async def rewrite_metadata(
    rewrite_request: RewriteMetadataRequest,
    content_optimization_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    content_service: ContentRewriteService = Depends(get_content_rewrite_service),
    rag_service: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    # Load optimization + snapshot
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    metadata = {
        "tenant_id": str(db_content_optimization.tenant_id),
    }
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata=metadata,
    ):
        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_RW_META,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=content_optimization_id,
                amount=settings.COST_PER_CONT_OPT_RW_META,
                operation=SpendingOperation.CONT_OPT_RW_META,
            ),
        )

        all_db_contents = await crud_page_content.get_by_document(
            db, document_id=content_optimization_id
        )
        full_page_content = "\n\n".join(
            pc.content for pc in all_db_contents if pc.content is not None
        )

        current_metadata = await get_content_optimization_metadata(
            content_optimization_id, db, current_user
        )

        # Select current section from metadata type
        match rewrite_request.selected_metadata:
            case MetadataType.TITLE:
                current_section = current_metadata.title or ""
            case MetadataType.DESCRIPTION:
                current_section = current_metadata.description or ""
            case _:
                current_section = ""

        selection: str = rewrite_request.selection

        # Locate selection span
        span = find_selection_span(
            current_section=current_section,
            selection=selection,
            selection_start=rewrite_request.selection_start,
            selection_end=rewrite_request.selection_end,
        )
        if span is None:
            meta = {
                "reason": "selection_not_found",
                "operation": rewrite_request.operation.value,
            }
            return StreamingResponse(
                make_not_found_stream(meta),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        sel_start, sel_end = span
        pre = current_section[:sel_start]
        post = current_section[sel_end:]

        # Constraints
        section_type = rewrite_request.selected_metadata.value.capitalize()
        target_length = compute_target_length(
            rewrite_request.operation, section_type, len(selection)
        )
        language = (
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )

        # Context
        rag_context = "\n\n".join(
            f"score: {knowledge['score']}\ntext: {knowledge['text']}"
            for knowledge in await rag_service.retrieve(
                current_section, content_service.ai_service
            )
        )
        geo = db_content_optimization.country

        # Mask + prompt
        masked_selection, mask_map = mask_text(selection)
        focus_keyword = db_content_optimization.focus_keyword

        ctx = {
            "operation": (
                rewrite_request.operation.value if rewrite_request.operation else ""
            ),
            "keywords": (
                ", ".join(rewrite_request.keywords)
                if rewrite_request.keywords
                else None
            ),
            "target_length": target_length,
            "language": language or None,
            "extra_prompt": (
                (rewrite_request.prompt or "")
                if rewrite_request.operation == RewriteOperation.CUSTOM
                else ""
            ),
            "selection": selection,
            "pre": pre[-MAX_CONTEXT_NEIGHBOR_CHARS:],
            "post": post[:MAX_CONTEXT_NEIGHBOR_CHARS],
            "masked_selection": masked_selection,
            "section_type": section_type,
            "page_markdown": full_page_content,
            "rag_context": rag_context,
            "geo": geo,
            "focus_keyword": focus_keyword,
        }
        rendered_user = render_prompt("rewrite/user-metadata", ctx)

        return StreamingResponse(
            content_service.create_sse_stream(
                mode=StreamMode.REWRITE,
                request_obj=rewrite_request,
                rendered_user=rendered_user,
                selection=selection,
                current_section=current_section,
                sel_start=sel_start,
                sel_end=sel_end,
                section_type=section_type,
                mask_map=mask_map,
                content_optimization_id=content_optimization_id,
                page_content_id=None,
                full_replace_on_generate=True,
                disconnect_check=request.is_disconnected,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )


@router.post("/{content_optimization_id}/page_contents/{page_content_id}/generate")
@observe(name="generate_page_content", as_type="generation")
async def generate_page_content(
    generate_request: GenerateRequest,
    content_optimization_id: int,
    page_content_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    content_service: ContentRewriteService = Depends(get_content_rewrite_service),
    rag_service: RAGService = Depends(get_rag_service),
) -> StreamingResponse:
    # Load page content
    db_page_content = await crud_page_content.get(db, id=page_content_id)
    if db_page_content is None:
        raise HTTPException(status_code=404, detail="PageContent not found")

    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    metadata = {
        "tenant_id": str(db_content_optimization.tenant_id),
    }
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata=metadata,
    ):
        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_GEN,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=content_optimization_id,
                amount=settings.COST_PER_CONT_OPT_GEN,
                operation=SpendingOperation.CONT_OPT_GEN,
            ),
        )

        # Constraints
        if generate_request.operation == GenerateOperation.GENERATE_HEADING:
            section_type = "Heading"
            above_page_contents, below_page_contents = (
                await crud_page_content.get_above_below(
                    db, db_obj=db_page_content, n=10, section_type=section_type
                )
            )
        else:
            above_page_contents, below_page_contents = (
                await crud_page_content.get_above_below(
                    db, db_obj=db_page_content, n=10
                )
            )
            section_type = getattr(db_page_content, "type", None) or "Paragraph"

        current_heading_content, next_heading_content = (
            await crud_page_content.get_above_below(
                db, db_obj=db_page_content, n=1, section_type="Heading"
            )
        )
        current_heading = (
            current_heading_content[0].content if current_heading_content else None
        )
        next_heading = next_heading_content[0].content if next_heading_content else None
        language = (
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )

        # Context
        prev_section = "\n".join(
            page_content.content for page_content in above_page_contents
        )
        next_section = "\n".join(
            page_content.content for page_content in below_page_contents
        )
        prev_short = take_left_context(prev_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        next_short = take_right_context(next_section, MAX_CONTEXT_NEIGHBOR_CHARS)
        try:
            rag_context = "\n\n".join(
                f"score: {knowledge['score']}\ntext: {knowledge['text']}"
                for knowledge in await rag_service.retrieve(
                    prev_section + "\n\n" + next_section, content_service.ai_service
                )
            )

        except Exception as e:
            logger.error(f"Error retrieving RAG context: {str(e)}")
            rag_context = None

        # Prompt context
        target_length = 400
        focus_keyword = db_content_optimization.focus_keyword
        ctx = {
            "operation": (
                generate_request.operation.value if generate_request.operation else ""
            ),
            "keywords": (
                ", ".join(generate_request.keywords)
                if generate_request.keywords
                else None
            ),
            "target_length": target_length,
            "language": language or None,
            "extra_prompt": (
                (generate_request.prompt or "")
                if generate_request.operation == RewriteOperation.CUSTOM
                else ""
            ),
            "current_heading": current_heading,
            "next_heading": next_heading,
            "prev_short": prev_short,
            "next_short": next_short,
            "section_type": section_type,
            "rag_context": rag_context,
            "focus_keyword": focus_keyword,
        }

        operation = generate_request.operation

        FULLPAGE_OPERATIONS = frozenset(
            {
                GenerateOperation.GENERATE_FAQ,
                GenerateOperation.GENERATE_SUMMARY,
                GenerateOperation.GENERATE_HEADING,
            }
        )

        if operation in FULLPAGE_OPERATIONS:
            all_db_contents = await crud_page_content.get_by_document(
                db, document_id=content_optimization_id
            )
            if operation == GenerateOperation.GENERATE_HEADING:
                full_page_content = "\n\n".join(
                    pc.content
                    for pc in all_db_contents
                    if pc.content is not None and pc.type == "Heading"
                )
            else:
                full_page_content = "\n\n".join(
                    pc.content for pc in all_db_contents if pc.content is not None
                )
            ctx["page_markdown"] = full_page_content

            if operation == GenerateOperation.GENERATE_FAQ:
                assert db_content_optimization.brief is not None
                competitor_questions = await get_competitor_questions(
                    document_id=db_content_optimization.brief.id, db=db
                )
                ctx["competitor_questions"] = "\n".join(competitor_questions)

        FULLPAGE_TEMPLATE_OPERATIONS = frozenset(
            {
                GenerateOperation.GENERATE_FAQ,
                GenerateOperation.GENERATE_SUMMARY,
            }
        )
        template = (
            "generate/user-fullpage"
            if operation in FULLPAGE_TEMPLATE_OPERATIONS
            else "generate/user"
        )
        rendered_user = render_prompt(template, ctx)

        return StreamingResponse(
            content_service.create_sse_stream(
                mode=StreamMode.GENERATE,
                request_obj=generate_request,
                rendered_user=rendered_user,
                section_type=section_type,
                content_optimization_id=content_optimization_id,
                page_content_id=page_content_id,
                full_replace_on_generate=False,
                disconnect_check=request.is_disconnected,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )


@router.get("/{content_optimization_id}/keyword_reasoning/{brief_keyword_id}")
async def get_keyword_reasoning(
    content_optimization_id: int,
    brief_keyword_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    brief_id = db_content_optimization.brief_id
    if brief_id is None:
        raise HTTPException(status_code=400, detail="ContentOptimization has no brief")

    document_resource = await crud_document_resources.get_latest_by_type(
        db,
        document_id=content_optimization_id,
        resource_type="keyword_reasonings",
    )

    if document_resource is None or document_resource.content is None:
        # No cache at all → generate fresh and return
        return await generate_keyword_reasoning(
            content_optimization_id=content_optimization_id,
            brief_keyword_id=brief_keyword_id,
            refresh=True,
            db=db,
            current_user=current_user,
            ai_service=ai_service,
        )

    ref_weights = await crud_briefs.get_keyword_scoring_weights(db, brief_id=brief_id)
    cached_weights = document_resource.content.get("weights") or None
    cached_reasonings: dict[str, dict[str, Any]] = (
        document_resource.content.get("reasonings") or {}
    )

    # If weights changed, rebuild from scratch.
    if not cached_weights or cached_weights != ref_weights:
        return await generate_keyword_reasoning(
            content_optimization_id=content_optimization_id,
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
            content_optimization_id=content_optimization_id,
            brief_keyword_id=brief_keyword_id,
            refresh=False,
            ref_weights=ref_weights,
            db=db,
            current_user=current_user,
            ai_service=ai_service,
        )

    # Cache hit 🎯
    return reasoning


@router.post("/{content_optimization_id}/generate_keyword_reasoning/{brief_keyword_id}")
@observe(name="generate_keyword_reasoning", as_type="generation")
async def generate_keyword_reasoning(
    content_optimization_id: int,
    brief_keyword_id: int,
    refresh: bool = False,
    ref_weights: list[float] | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    db_brief_keyword = await crud_brief_keyword.get(db, id=brief_keyword_id)
    if db_brief_keyword is None:
        raise HTTPException(status_code=404, detail="BriefKeyword not found")
    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata={"tenant_id": str(db_content_optimization.tenant_id)},
    ):
        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_GEN_KW_REASONING,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=db_content_optimization.id,
                amount=settings.COST_PER_CONT_OPT_GEN_KW_REASONING,
                operation=SpendingOperation.CONT_OPT_GEN_KW_REASONING,
            ),
        )

        # 2) Compute reference weights if not passed in
        if ref_weights is None:
            brief_id = db_content_optimization.brief_id
            if brief_id is None:
                raise HTTPException(
                    status_code=400, detail="ContentOptimization has no brief"
                )
            ref_weights = await crud_briefs.get_keyword_scoring_weights(
                db, brief_id=brief_id
            )

        # 3) Load existing document_resource for this content_optimization
        document_resource = await crud_document_resources.get_latest_by_type(
            db,
            document_id=db_content_optimization.id,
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
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )
        focus_keyword = db_content_optimization.focus_keyword
        # Use the primary keyword intent for now
        assert db_content_optimization.brief_id is not None
        db_primary_keyword = await crud_brief_keyword.get_brief_primary_keyword(
            db, document_id=db_content_optimization.brief_id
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

        rendered_user = render_prompt("keyword_reasonings/user", ctx)
        rendered_system = render_prompt("keyword_reasonings/system", {})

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
        reasonings[str(db_brief_keyword.id)] = reasoning

        # Always keep weights in sync
        doc_content["weights"] = ref_weights

        # 6) Persist to DB: create or update
        if document_resource is None or document_resource.content is None:
            # Create a new row
            document_resource = await crud_document_resources.create(
                db,
                obj_in=DocumentResourceCreate(
                    document_id=db_content_optimization.id,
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
        db_reasoning = db_reasonings.get(str(db_brief_keyword.id))

        # For this endpoint, return only this keyword’s reasoning
        return db_reasoning or {}


@router.get("/{content_optimization_id}/ai_headlines")
async def get_ai_headlines(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    if (
        document_resource := await crud_document_resources.get_latest_by_type(
            db,
            document_id=content_optimization_id,
            resource_type="ai_headlines",
        )
    ) is None or document_resource.content is None:
        # Return empty if no headlines generated yet
        return {}

    return document_resource.content


@router.post("/{content_optimization_id}/generate_headlines")
@observe(name="generate_ai_headlines", as_type="generation")
async def generate_ai_headlines(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    ai_service: AIService = Depends(get_ai_service),
) -> dict[str, Any]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    with propagate_attributes(
        user_id=str(current_user.id),
        session_id=str(db_content_optimization.id),
        metadata={
            "tenant_id": str(db_content_optimization.tenant_id),
        },
    ):

        await ensure_tenant_has_credits(
            db,
            tenant_id=db_content_optimization.tenant_id,
            required_credits=settings.COST_PER_CONT_OPT_GEN_HEADLINES,
        )
        await crud_tenant_spending_events.create(
            db,
            obj_in=TenantSpendingEventCreateDB(
                tenant_id=db_content_optimization.tenant_id,
                user_id=current_user.id,
                document_id=db_content_optimization.id,
                amount=settings.COST_PER_CONT_OPT_GEN_HEADLINES,
                operation=SpendingOperation.CONT_OPT_GEN_HEADLINES,
            ),
        )

        # Context
        language = (
            db_content_optimization.language.value
            if isinstance(db_content_optimization.language, LanguageEnum)
            else None
        )
        focus_keyword = db_content_optimization.focus_keyword
        db_related_keywords = (
            await crud_brief_keyword.get_brief_suggested_keywords(
                db, document_id=db_content_optimization.brief_id
            )
            if db_content_optimization.brief_id
            else []
        )
        related_keywords = [
            f"{bk.keyword.keyword_text}: {bk.score:0.2f}" for bk in db_related_keywords
        ]

        all_db_contents = await crud_page_content.get_by_document(
            db, document_id=db_content_optimization.id
        )
        full_page_content = "\n\n".join(
            pc.content for pc in all_db_contents if pc.content is not None
        )
        page_type = "Informational"

        # Prompt context
        ctx = {
            "language": language or None,
            "focus_keyword": focus_keyword,
            "related_keywords": "\n".join(related_keywords),
            "page_markdown": full_page_content,
            "page_type": page_type,
        }
        # TODO: change prompt name on langfuse
        rendered_user = render_prompt("ai_headlines/user", ctx)

        response = await ai_service.create_chat_completion(
            messages=[
                {"role": "user", "content": rendered_user},
            ]
        )
        if not response.choices or response.choices[0].message.content is None:
            raise HTTPException(status_code=500, detail="AI service returned no response")
        content = response.choices[0].message.content
        if content.startswith("```") and content.endswith("```"):
            # Strip code block markers if present
            content = "\n".join(content.split("\n")[1:-1])

        json_content: dict[str, Any] = json.loads(content)

        if (
            document_resource := await crud_document_resources.create(
                db,
                obj_in=DocumentResourceCreate(
                    document_id=db_content_optimization.id,
                    resource_type="ai_headlines",
                    content=json_content,
                ),
            )
        ) is None or document_resource.content is None:
            raise HTTPException(
                status_code=500, detail="Failed to save generated headlines"
            )

        return document_resource.content


@router.post("/{content_optimization_id}/share")
async def share_to(
    share_request: ShareRequest,
    content_optimization_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    fast_mail: FastMail = Depends(get_fast_mail),
) -> dict[str, str]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    tenant = await crud_tenants.get(db, id=db_content_optimization.tenant_id)

    message = MessageSchema(
        subject=f"{current_user.first_name} {current_user.last_name} shared a document with you",
        recipients=[share_request.email],
        template_body={
            "subject": f"{current_user.first_name} {current_user.last_name} shared: ",
            "sender_name": f"{current_user.first_name} {current_user.last_name}",
            "team_name": f"{tenant.name if tenant else ''}",
            "page_title": f"{db_content_optimization.title}",
            "page_url": f"{share_request.document_url}",
            "message": "The following document has been shared with you:",
            "sent_at": datetime.datetime.now().strftime("%B %d, %Y at %I:%M %p"),
            "locale": "en",
        },
        subtype=MessageType.plain,
    )

    background_tasks.add_task(
        fast_mail.send_message,
        message,
        html_template="share_document.html.jinja",
        plain_template="share_document.txt.jinja",
    )

    if (
        db_shared_to := await crud_document_resources.create(
            db,
            obj_in=DocumentResourceCreate(
                document_id=content_optimization_id,
                resource_type="shared_to",
                content={
                    "email": share_request.email.email,
                    "document_url": share_request.document_url.encoded_string(),
                },
            ),
        )
    ) is None or db_shared_to.content is None:
        raise HTTPException(status_code=500, detail="Failed to save shared_to record")

    return db_shared_to.content


@router.get("/{content_optimization_id}/shared_to")
async def get_shared_to(
    content_optimization_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    fast_mail: FastMail = Depends(get_fast_mail),
) -> list[dict[str, str | int]]:
    db_content_optimization = await crud_content_optimization.get(
        db, id=content_optimization_id
    )
    if db_content_optimization is None:
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    db_shared_to = await crud_document_resources.get_all_by_type(
        db, document_id=content_optimization_id, resource_type="shared_to"
    )

    result = [
        {
            "id": record.id,
            "email": x["email"],
            "created_at": record.created_at.isoformat(),
        }
        for record in db_shared_to
        if (x := record.content) is not None
    ]

    return result
