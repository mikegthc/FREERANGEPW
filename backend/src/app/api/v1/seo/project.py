from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi_limiter.depends import RateLimiter
from loguru import logger
from sqlalchemy import String, func, select
from sqlalchemy import cast as sa_cast
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import (
    get_current_user,
    get_default_tenant,
)
from src.app.core.db.database import get_db
from src.app.core.utils.select_querying import apply_filters_select
from src.app.crud import (
    crud_projects,
)
from src.app.models.seo import (
    Project,
)
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from src.app.schemas.project import (
    DocumentHistogramData,
    ProjectCreate,
    ProjectCreateDB,
    ProjectInDB,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
)

router = APIRouter(tags=["projects"])


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    """Get a specific project by ID."""
    if (db_project := await crud_projects.get(db, id=project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if not current_user.is_superuser and default_tenant.id != db_project.tenant_id:
        raise HTTPException(
            status_code=403, detail="Not enough permissions to access this project"
        )

    histograms = await crud_projects.get_document_histograms(db, [project_id])
    project_hist = histograms.get(project_id, {})

    document_histogram = [
        DocumentHistogramData(document_type=doc_type, count=count)
        for doc_type, count in project_hist.items()
    ]

    base = ProjectResponse.model_validate(db_project)
    return base.model_copy(update={"document_histogram": document_histogram})


@router.get("", response_model=ProjectListResponse)
async def get_projects(
    request: Request,
    tenant_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    search: str | None = None,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> ProjectListResponse:
    base_q = (
        select(Project)
        .outerjoin(User, Project.created_by_id == User.id)
        .where(Project.is_deleted.is_(False))
    )

    if not current_user.is_superuser:
        base_q = base_q.join(TenantUser, Project.tenant_id == TenantUser.tenant_id).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted.is_(False),
        )

    if tenant_id:
        base_q = base_q.where(Project.tenant_id == tenant_id)

    if search:
        search = search.strip()
        if search:
            base_q = base_q.where(
                sa_cast(Project.id, String).like(f"{search}%")
                | Project.title.ilike(f"%{search}%")
            )

    base_q = apply_filters_select(
        base_q,
        Project,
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

    list_stmt = base_q.order_by(Project.created_at.desc()).offset(skip).limit(limit)

    result = await db.execute(list_stmt)
    db_projects = result.scalars().all()

    project_ids = [p.id for p in db_projects]
    histograms = await crud_projects.get_document_histograms(db, project_ids)

    items = []
    for project in db_projects:
        project_hist = histograms.get(project.id, {})
        document_histogram = [
            DocumentHistogramData(document_type=doc_type, count=count)
            for doc_type, count in project_hist.items()
        ]

        base = ProjectResponse.model_validate(project)
        items.append(
            base.model_copy(update={"document_histogram": document_histogram})
        )

    return ProjectListResponse(items=items, skip=skip, limit=limit, total=total)


@router.post(
    "",
    response_model=ProjectInDB,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RateLimiter(times=15, seconds=60))],
)
async def create_project(
    project: ProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Project:
    """Create a new Project for a tenant."""
    tenant_id = None

    selected_tenant_id = project.tenant_id

    if selected_tenant_id and current_user.is_superuser:
        # Superuser is allowed to create a project for any tenant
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
    project_data = project.model_dump(
        exclude={"tenant_id", "created_by_id"}
    )

    # Create internal project object with required fields
    project_db = ProjectCreateDB(
        **project_data, created_by_id=current_user.id, tenant_id=tenant_id
    )

    # Create the project
    db_project = await crud_projects.create(
        db, obj_in=project_db
    )
    logger.info(
        f"Created project for tenant {tenant_id} with data: {db_project}"
    )
    return db_project


@router.put("/{project_id}", response_model=ProjectInDB)
async def update_project(
    project_id: int,
    project: ProjectUpdate,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> Project:
    """Update a specific project."""
    if (db_project := await crud_projects.get(db, id=project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if not current_user.is_superuser and default_tenant.id != db_project.tenant_id:
        raise HTTPException(
            status_code=403, detail="Not enough permissions to update this project"
        )

    try:
        updated_project = await crud_projects.update(
            db, db_obj=db_project, obj_in=project
        )
        return updated_project
    except Exception as e:
        logger.error(f"Error updating project {project_id}: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    default_tenant: Tenant = Depends(get_default_tenant),
    current_user: User = Depends(get_current_user),
) -> None:
    """Soft delete a project."""
    if (db_project := await crud_projects.get(db, id=project_id)) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if not current_user.is_superuser and default_tenant.id != db_project.tenant_id:
        raise HTTPException(
            status_code=403, detail="Not enough permissions to delete this project"
        )

    db_project = await crud_projects.delete(db, id=project_id)
    if db_project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    logger.info(f"Deleted project with ID {project_id}")
    return
