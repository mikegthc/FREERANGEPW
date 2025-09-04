from collections.abc import AsyncIterator, Sequence

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from fastapi_limiter.depends import RateLimiter
from jinja2 import Template
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user, get_default_tenant
from src.app.core.config import settings
from src.app.core.db.database import get_db
from src.app.crud import crud_content_optimization, crud_page_content
from src.app.models.seo import (
    Brief,
    ContentOptimization,
    PageContent,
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
    PageContentCreate,
    PageContentResponse,
    PageContentUpdate,
    PageMetadataResponse,
    RewriteRequest,
)
from src.app.services.ai_service import AIService

router = APIRouter(tags=["content_optimization"])


@router.get("", response_model=ContentOptimizationListResponse)
async def get_content_optimizations(
    tenant_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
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

    if tenant_id:
        base_q = base_q.where(ContentOptimization.tenant_id == tenant_id)

    if search:
        search = search.strip()
        if search:
            base_q = base_q.outerjoin(
                TrackedPage, TrackedPage.brief_id == ContentOptimization.brief_id
            ).where(
                ContentOptimization.brief.has(
                    (Brief.title.ilike(f"%{search}%"))
                    | (Brief.description.ilike(f"%{search}%"))
                    | (Brief.focus_keyword.ilike(f"%{search}%"))
                )
                | TrackedPage.main_url.ilike(f"%{search}%")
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
async def create_content_optimization(
    content_optimization: ContentOptimizationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimization:
    """Create a new Content Optimization for a tenant."""
    try:
        tenant_id = None

        if content_optimization.tenant_id and current_user.is_superuser:
            # Superuser is allowed to create a content optimization for any tenant
            tenant_id = content_optimization.tenant_id
        elif content_optimization.tenant_id:
            # Verify if user is associated with the provided tenant
            stmt_tu = (
                select(TenantUser)
                .where(
                    TenantUser.user_id == current_user.id,
                    TenantUser.tenant_id == content_optimization.tenant_id,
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
                .where(TenantUser.user_id == current_user.id, TenantUser.is_deleted.is_(False))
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
        content_optimization_data = content_optimization.model_dump(exclude={"tenant_id", "created_by_id"})

        # Create internal content optimization object with required fields
        content_optimization_db = ContentOptimizationCreate(
            **content_optimization_data, created_by_id=current_user.id, tenant_id=tenant_id
        )

        # Create the content optimization
        db_content_opt = await crud_content_optimization.create(db, obj_in=content_optimization_db)
        logger.info(f"Created content optimization for tenant {tenant_id} with data: {db_content_opt}")
        return db_content_opt
    except Exception as e:
        logger.error(f"Error creating content_optimization: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.get("/{content_optimization_id}", response_model=ContentOptimizationInDB)
async def get_content_optimization(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ContentOptimization:
    """Get a specific content optimization by ID."""
    if (db_content_optimization := await crud_content_optimization.get(db, id=content_optimization_id)) is None:
        raise HTTPException(status_code=404, detail="Content optimization not found")

    return db_content_optimization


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

    if (db_page_snapshot := db_content_optimization.page_snapshot) is None:
        raise HTTPException(status_code=404, detail="Page snapshot not found for this content optimization")

    metadata = db_page_snapshot.page_metadata

    # Maybe move this to a new db field and update it when the page snapshot is created
    title = metadata.get("title") or metadata.get("ogTitle") or metadata.get("og:title") or ""
    description = metadata.get("description") or metadata.get("ogDescription") or metadata.get("og:description") or ""

    return PageMetadataResponse(
        title=title,
        description=description,
    )


@router.get("/{content_optimization_id}/page_contents", response_model=list[PageContentResponse])
async def get_page_contents(
    content_optimization_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Sequence[PageContent]:
    """Get the page content of given content optimization by ID."""
    result = await db.execute(
        select(ContentOptimization).where(
            ContentOptimization.id == content_optimization_id, ContentOptimization.is_deleted.is_(False)
        )
    )
    if not (content_optimization := result.scalar_one_or_none()):
        raise HTTPException(status_code=404, detail="ContentOptimization not found")

    page_contents = await crud_page_content.get_by_snapshot(db=db, snapshot_id=content_optimization.page_snapshot_id)

    return page_contents


@router.get("/{content_optimization_id}/page_contents/{page_content_id}", response_model=PageContentResponse)
async def get_page_content(
    content_optimization_id: int,
    page_content_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageContent:
    """Get the page content of given content optimization by ID."""
    # TODO: Maybe add access control here to ensure user can see this page content

    if (db_page_content := await crud_page_content.get(db, id=page_content_id)) is None:
        raise HTTPException(status_code=404, detail="PageContent not found")

    return db_page_content


@router.post("/{content_optimization_id}/page_contents/", response_model=PageContentResponse)
async def create_page_content(
    content_optimization_id: int,
    page_content: PageContentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PageContent:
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
) -> PageContent:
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


@router.post("/{content_optimization_id}/page_contents/{page_content_id}/rewrite")
async def rewrite(
    rewrite_request: RewriteRequest,
    content_optimization_id: int,
    page_content_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    if (db_page_content := await crud_page_content.get(db, id=page_content_id)) is None:
        raise HTTPException(status_code=404, detail="PageContent not found")

    above_page_content, below_page_content = await crud_page_content.get_above_below(
        db, db_obj=db_page_content
    )
    # however you build your async client
    ai_service = AIService(api_key=settings.OPENAI_API_KEY)

    instructions = """You are a precise document editor. Modify only the necessary text to satisfy the operation.
- Never ask the user for more information; operate only on the provided inputs.
- If the selection is not found in any section, return the current section unchanged.
- Keep facts consistent; preserve formatting, numbers, links, and citations.
"""

    user_template = """# OPERATION
{{ operation }}

# OUTPUT_MODE
{{ output_mode }}

# CONSTRAINTS
{% if keywords %}keywords: {{ keywords }}{% endif %}
{% if target_length %}target_length: {{ target_length }}{% endif %}
{% if style_guidelines %}style_guidelines: {{ style_guidelines }}{% endif %}
{% if do_not_change %}do_not_change: {{ do_not_change }}{% endif %}

# SELECTION
{{ selection }}

# CONTEXT
<prev>
{{ prev_section }}
</prev>
<current>
{{ current_section }}
</current>
<next>
{{ next_section }}
</next>
"""

    ctx = {
        "selection": rewrite_request.selection,
        "prev_section": above_page_content.content if above_page_content else "",
        "current_section": db_page_content.content,
        "next_section": below_page_content.content if below_page_content else "",
        "operation": rewrite_request.operation,
        "keywords": (
            ", ".join(rewrite_request.keywords) if rewrite_request.keywords else ""
        ),
        "do_not_change": "product names, version numbers, URLs",
        "output_mode": "text",
    }

    rendered_user = Template(user_template).render(**ctx).strip()

    # IMPORTANT: include a model and set store=True if you want to resume later
    stream = await ai_service.create_response_stream(
        input=rendered_user,  # a plain string is valid for Responses API input
        instructions=instructions,
        stream=True,
        store=True,
        previous_response_id=rewrite_request.response_id,
    )

    async def sse_stream() -> AsyncIterator[bytes]:
        yield b"event: stream_open\ndata: {}\n\n"
        response_id = None

        async for event in stream:
            # optional: allow client disconnects to stop upstream work
            if await request.is_disconnected():
                break

            # Response object created (get the id early)
            if event.type == "response.created":
                response_id = event.response.id
                yield f"event: response_id\ndata: {response_id}\n\n".encode()

            # Text token delta
            elif event.type == "response.output_text.delta":
                # 'delta' is a plain string token chunk
                yield f"event: delta\ndata: {event.delta}\n\n".encode()

            # One text output finished (useful if the model emits multiple outputs)
            elif event.type == "response.output_text.done":
                yield b"event: segment_done\ndata: {}\n\n"

            # Final response w/ usage, id, etc.
            elif event.type == "response.completed":
                response_id = response_id or event.response.id
                # usage is attached to the final response object
                if getattr(event.response, "usage", None):
                    yield (
                        "event: usage\n"
                        f"data: {event.response.usage.model_dump_json()}\n\n"
                    ).encode()

            # Errors
            elif event.type == "response.error":
                msg = getattr(event, "error", None)
                yield f"event: error\ndata: {getattr(msg, 'message', 'unknown error')}\n\n".encode()

        yield b"event: stream_done\ndata: {}\n\n"

    return StreamingResponse(
        sse_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
