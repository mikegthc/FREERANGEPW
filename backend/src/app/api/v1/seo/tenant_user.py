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
        tenants = result.scalars().all()

        # If current user is superuser, include all tenants and mark associated tenants
        if not current_user.is_superuser and tenants:
            tenants[0].selected = True # Mark first tenant as selected
        else:
            stmt = select(Tenant).where(
                Tenant.is_deleted == False
            ).order_by(Tenant.name)
            result = await db.execute(stmt)
            all_tenants = result.scalars().all()
            
            for tenant in all_tenants:
                if tenant not in tenants:
                    tenant.selected = True # Mark first associated tenant as selected for superusers
                    break
            tenants = all_tenants
    
        return tenants
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )

