from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_current_superuser, get_current_user, get_db
from src.app.crud import crud_projects, crud_tenants
from src.app.models.user import User
from src.app.schemas.seo import ProjectCreate, ProjectCreateDB, ProjectInDB, ProjectUpdate, ProjectWithPages

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("/", response_model=ProjectInDB)
async def create_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_in: ProjectCreate,
    current_user: User = Depends(get_current_superuser)
) -> ProjectInDB:
    """
    Create new project.
    """
    # Check if tenant exists
    tenant = await crud_tenants.get(db=db, id=project_in.tenant_id)
    if not tenant:
        raise HTTPException(
            status_code=404,
            detail=f"Tenant with id {project_in.tenant_id} not found"
        )
    
    # Create project
    db_obj = await crud_projects.create(
        db=db,
        obj_in=project_in
    )
    return ProjectInDB.model_validate(db_obj)


@router.get("/", response_model=List[ProjectInDB])
async def read_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = 0,
    limit: int = 100
) -> List[ProjectInDB]:
    """
    Get list of projects.
    """
    projects = await crud_projects.get_multi(db=db, skip=skip, limit=limit)
    return [ProjectInDB.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectInDB)
async def read_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> ProjectInDB:
    """
    Get project by ID.
    """
    project = await crud_projects.get(db=db, id=project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectInDB.model_validate(project)


@router.put("/{project_id}", response_model=ProjectInDB)
async def update_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_id: int,
    project_in: ProjectUpdate,
    current_user: User = Depends(get_current_superuser)
) -> ProjectInDB:
    """
    Update project.
    """
    project = await crud_projects.get(db=db, id=project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Update project
    project = await crud_projects.update(
        db=db,
        db_obj=project,
        obj_in=project_in
    )
    return ProjectInDB.model_validate(project)


@router.delete("/{project_id}", response_model=ProjectInDB)
async def delete_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_id: int,
    current_user: User = Depends(get_current_superuser)
) -> ProjectInDB:
    """
    Delete project.
    """
    project = await crud_projects.get(db=db, id=project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project = await crud_projects.delete(db=db, id=project_id)
    return ProjectInDB.model_validate(project)