from typing import List
import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_current_superuser, get_current_user, get_db
from src.app.crud import crud_tenants
from src.app.models.user import User
from src.app.schemas.seo import TenantCreate, TenantCreateDB, TenantInDB, TenantUpdate, TenantWithProjects

router = APIRouter(prefix="/tenants", tags=["tenants"])
logger = logging.getLogger(__name__)


@router.post("/", response_model=TenantInDB)
async def create_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_in: TenantCreate,
    current_user: User = Depends(get_current_superuser)
) -> TenantInDB:
    """
    Create new tenant.
    Requires admin privileges.
    """
    try:
        if not current_user.is_superuser:
            raise HTTPException(status_code=403, detail="Not enough permissions")
        
        # Check if tenant with this name already exists
        db_tenant = await crud_tenants.get_by_name(db, name=tenant_in.name)
        if db_tenant:
            raise HTTPException(status_code=400, detail="Tenant with this name already exists")
        
        # Create tenant with current user as creator
        tenant_db = TenantCreateDB(
            name=tenant_in.name,
            description=tenant_in.description,
            created_by_id=current_user.id
        )
        
        return await crud_tenants.create(
            db,
            obj_in=tenant_db,
            user_id=current_user.id
        )
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Error creating tenant: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"An error occurred while creating the tenant: {str(e)}"
        )


@router.get("/", response_model=List[TenantInDB])
async def read_tenants(
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    current_user: User = Depends(get_current_user),
) -> List[TenantInDB]:
    """
    Retrieve tenants.
    """
    return await crud_tenants.get_multi(db, skip=skip, limit=limit)


@router.get("/{tenant_id}", response_model=TenantWithProjects)
async def read_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_id: int,
    current_user: User = Depends(get_current_user)
) -> TenantWithProjects:
    """
    Get tenant by ID.
    """
    db_tenant = await crud_tenants.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return db_tenant


@router.put("/{tenant_id}", response_model=TenantInDB)
async def update_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_id: int,
    tenant_in: TenantUpdate,
    current_user: User = Depends(get_current_superuser)
) -> TenantInDB:
    """
    Update a tenant.
    Requires admin privileges.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    db_tenant = await crud_tenants.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    return await crud_tenants.update(
        db,
        db_obj=db_tenant,
        obj_in=tenant_in,
        updated_by_id=current_user.id
    )


@router.delete("/{tenant_id}", response_model=TenantInDB)
async def delete_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_id: int,
    current_user: User = Depends(get_current_superuser)
) -> TenantInDB:
    """
    Delete a tenant.
    Requires admin privileges.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    db_tenant = await crud_tenants.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    return await crud_tenants.delete(db, id=tenant_id) 