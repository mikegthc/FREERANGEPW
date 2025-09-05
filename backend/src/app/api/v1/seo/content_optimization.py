from collections.abc import Sequence

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi_limiter.depends import RateLimiter
from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user, get_default_tenant
from src.app.core.db.database import get_db
from src.app.crud import crud_content_optimization, crud_page_content
from src.app.models.seo import (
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
)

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
                TrackedPage, TrackedPage.document_id == ContentOptimization.brief.id
            ).where(
                ContentOptimization.brief.title.ilike(f"%{search}%")
                | ContentOptimization.brief.description.ilike(f"%{search}%")
                | ContentOptimization.brief.focus_keyword.ilike(f"%{search}%")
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
