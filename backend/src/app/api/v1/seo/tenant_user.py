from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.app.core.db.database import get_db
from src.app.models.tenant_user import TenantUser
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.api.dependencies import get_current_user
from src.app.schemas.tenant_user import TenantUserCreate, TenantUserOut
from src.app.schemas.tenant import TenantOut
from datetime import datetime, UTC
from typing import List
from loguru import logger

router = APIRouter(tags=["tenant-users"])

@router.post("", response_model=TenantUserOut, status_code=status.HTTP_201_CREATED)
async def create_tenant_user(
    tenant_user: TenantUserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new tenant-user association."""
    # Check if association already exists
    stmt = select(TenantUser).where(
        TenantUser.user_id == tenant_user.user_id,
        TenantUser.tenant_id == tenant_user.tenant_id
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User is already associated with this tenant"
        )
    
    # Create new association
    new_tenant_user = TenantUser(
        user_id=tenant_user.user_id,
        tenant_id=tenant_user.tenant_id,
        role=tenant_user.role,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC)
    )
    
    try:
        db.add(new_tenant_user)
        await db.commit()
        await db.refresh(new_tenant_user)
        return new_tenant_user
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        ) 

@router.get("", response_model=List[TenantOut], status_code=status.HTTP_200_OK)
async def get_tenants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all tenants associated to the current user or all for superusers"""
    logger.info(f"Getting tenants for user {current_user.id}")
    try:
        # Get all tenants assigned to the current user
        stmt = select(Tenant).join(
            TenantUser, 
            Tenant.id == TenantUser.tenant_id
        ).where(
            TenantUser.user_id == current_user.id,
            TenantUser.is_deleted == False,
            Tenant.is_deleted == False
        ).order_by(Tenant.name)

        result = await db.execute(stmt)
        user_tenants = result.scalars().all()
        user_tenant_ids = [t.id for t in user_tenants]

        # Get all tenants for superusers or just use the user's tenants
        if current_user.is_superuser:
            stmt = select(Tenant).where(
                Tenant.is_deleted == False
            ).order_by(Tenant.name)
            result = await db.execute(stmt)
            tenants = result.scalars().all()
        else:
            tenants = user_tenants

        # Convert to TenantOut and mark selected tenant
        tenant_out_list = []
        for i, tenant in enumerate(tenants):
            tenant_out = TenantOut.model_validate(tenant)
            
            if user_tenant_ids and tenant.id == user_tenant_ids[0]:
                # Mark the first assigned tenant as selected for regular users
                tenant_out.selected = True
            elif not user_tenant_ids and i == 0:
                # Mark the first tenant as selected (for superusers without assigned tenants)
                tenant_out.selected = True
                
            tenant_out_list.append(tenant_out)
            
        logger.info(f"Tenants for user {current_user.id}: {[t.name + ': ' + str(t.selected) for t in tenant_out_list]}")
        return tenant_out_list
    except Exception as e:
        logger.error(f"Error getting tenants for user {current_user.id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

