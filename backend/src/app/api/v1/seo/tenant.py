from collections.abc import Sequence
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.models.tenant import Tenant
from src.app.schemas.tenant import TenantCreate, TenantOut, TenantUpdate

router = APIRouter(tags=["tenants"])


@router.get("", response_model=list[TenantOut])
async def get_tenants(db: AsyncSession = Depends(get_db)) -> Sequence[Tenant]:
    result = await db.execute(select(Tenant).where(Tenant.is_deleted == False))
    tenants = result.scalars().all()
    return tenants


@router.post("", response_model=TenantOut, status_code=status.HTTP_201_CREATED)
async def create_tenant(tenant: TenantCreate, db: AsyncSession = Depends(get_db)) -> Tenant:
    now = datetime.now()
    new_tenant = Tenant(
        name=tenant.name,
        domain=tenant.domain,
        description=tenant.description,
        is_deleted=False,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(new_tenant)
        await db.flush()
        await db.commit()
        await db.refresh(new_tenant)
        return new_tenant
    except Exception as e:
        logger.error(f"Error creating tenant: {e}")
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.get("/{tenant_id}", response_model=TenantOut)
async def get_tenant(tenant_id: int, db: AsyncSession = Depends(get_db)) -> Tenant:
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False))
    tenant = result.scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


@router.put("/{tenant_id}", response_model=TenantOut)
async def update_tenant(tenant_id: int, tenant: TenantUpdate, db: AsyncSession = Depends(get_db)) -> Tenant:
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False))
    db_tenant = result.scalar_one_or_none()
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if tenant.name is not None:
        db_tenant.name = tenant.name
    if tenant.domain is not None:
        db_tenant.domain = tenant.domain
    if tenant.description is not None:
        db_tenant.description = tenant.description

    db_tenant.updated_at = datetime.now()
    await db.commit()
    await db.refresh(db_tenant)
    return db_tenant


@router.delete("/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tenant(tenant_id: int, db: AsyncSession = Depends(get_db)) -> None:
    result = await db.execute(select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False))
    db_tenant = result.scalar_one_or_none()
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    db_tenant.is_deleted = True
    db_tenant.updated_at = datetime.now()
    await db.commit()
    return
