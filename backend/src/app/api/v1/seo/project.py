from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ....api.dependencies import get_current_user
from ....core.db.database import get_db
from ....crud import project, tenant
from ....models import User
from ....schemas.seo import ProjectCreate, ProjectCreateDB, ProjectInDB, ProjectUpdate, ProjectWithPages

router = APIRouter()


@router.post("/", response_model=ProjectInDB)
async def create_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_in: ProjectCreate,
    current_user: dict = Depends(get_current_user)
) -> ProjectInDB:
    """
    Create new project.
    """
    # Verify tenant exists and user has access
    db_tenant = await tenant.get(db, id=project_in.tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Only superusers or users explicitly associated with the tenant can create projects
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Create project with current user as creator
    project_db = ProjectCreateDB(
        name=project_in.name,
        description=project_in.description,
        tenant_id=project_in.tenant_id,
        created_by_id=current_user["id"]
    )
    
    return await project.create(
        db,
        obj_in=project_db,
        user_id=current_user["id"]
    )


@router.get("/tenant/{tenant_id}", response_model=List[ProjectInDB])
async def read_tenant_projects(
    tenant_id: int,
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: dict = Depends(get_current_user)
) -> List[ProjectInDB]:
    """
    Retrieve projects for a specific tenant.
    """
    # Verify tenant exists
    db_tenant = await tenant.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    # Only superusers or users explicitly associated with the tenant can view projects
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await project.get_by_tenant(db, tenant_id=tenant_id, skip=skip, limit=limit)


@router.get("/{project_id}", response_model=ProjectWithPages)
async def read_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user)
) -> ProjectWithPages:
    """
    Get project by ID.
    """
    db_project = await project.get(db, id=project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only superusers or users explicitly associated with the tenant can view projects
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return db_project


@router.put("/{project_id}", response_model=ProjectInDB)
async def update_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_id: int,
    project_in: ProjectUpdate,
    current_user: dict = Depends(get_current_user)
) -> ProjectInDB:
    """
    Update a project.
    """
    db_project = await project.get(db, id=project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only superusers or users explicitly associated with the tenant can update projects
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Update project with current user as updater
    project_in_dict = project_in.model_dump()
    project_in_dict["updated_by_id"] = current_user["id"]
    
    return await project.update(
        db,
        db_obj=db_project,
        obj_in=project_in_dict,
        user_id=current_user["id"]
    )


@router.delete("/{project_id}", response_model=ProjectInDB)
async def delete_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_id: int,
    current_user: dict = Depends(get_current_user)
) -> ProjectInDB:
    """
    Delete a project.
    """
    db_project = await project.get(db, id=project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    # Only superusers or users explicitly associated with the tenant can delete projects
    if not current_user["is_superuser"]:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await project.delete(db, id=project_id, user_id=current_user["id"]) 