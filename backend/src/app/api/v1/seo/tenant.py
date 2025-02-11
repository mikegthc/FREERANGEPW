from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ....api.dependencies import get_current_user
from ....core.db.database import get_db
from ....crud import tenant
from ....models import User
from ....schemas.seo import TenantCreate, TenantInDB, TenantUpdate, TenantWithProjects

router = APIRouter()


@router.post("/", response_model=TenantInDB)
async def create_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_in: TenantCreate,
    current_user: User = Depends(get_current_user)
) -> TenantInDB:
    """
    Create new tenant.
    Requires admin privileges.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    # Check if tenant with this name already exists
    db_tenant = await tenant.get_by_name(db, name=tenant_in.name)
    if db_tenant:
        raise HTTPException(status_code=400, detail="Tenant with this name already exists")
    
    return await tenant.create(
        db,
        obj_in=tenant_in,
        created_by_id=current_user.id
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
    return await tenant.get_multi(db, skip=skip, limit=limit)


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
    db_tenant = await tenant.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return db_tenant


@router.put("/{tenant_id}", response_model=TenantInDB)
async def update_tenant(
    *,
    db: AsyncSession = Depends(get_db),
    tenant_id: int,
    tenant_in: TenantUpdate,
    current_user: User = Depends(get_current_user)
) -> TenantInDB:
    """
    Update a tenant.
    Requires admin privileges.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    db_tenant = await tenant.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    return await tenant.update(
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
    current_user: User = Depends(get_current_user)
) -> TenantInDB:
    """
    Delete a tenant.
    Requires admin privileges.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    db_tenant = await tenant.get(db, id=tenant_id)
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    
    return await tenant.delete(db, id=tenant_id) 