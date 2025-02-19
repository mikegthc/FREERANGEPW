from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.app.core.db.database import get_db
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from src.app.api.dependencies import get_current_user
from src.app.schemas.tenant_user import TenantUserCreate, TenantUserOut
from datetime import datetime, UTC

router = APIRouter(tags=["Tenant Users"])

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