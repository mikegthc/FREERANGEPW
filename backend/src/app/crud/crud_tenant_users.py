"""CRUD operations for tenant_users table."""
from typing import Optional, Union
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db.crud_base import BaseCRUD
from ..models.tenant_user import TenantUser
from ..schemas.tenant_user import TenantUserCreate, TenantUserBase


class TenantUserCRUD(BaseCRUD[TenantUser, TenantUserCreate, TenantUserBase]):
    """CRUD for tenant_user model."""

    async def get_tenant_user(
        self, 
        db: AsyncSession, 
        *, 
        user_id: int, 
        tenant_id: int
    ) -> Optional[TenantUser]:
        """
        Get tenant_user by user_id and tenant_id.
        
        Args:
            db: Database session
            user_id: ID of the user
            tenant_id: ID of the tenant
            
        Returns:
            TenantUser object if found, None otherwise
        """
        query = select(self.model).where(
            self.model.user_id == user_id,
            self.model.tenant_id == tenant_id,
            # self.model.is_deleted.is_(False) # do NOT filter out deleted entries
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()
    
    async def get_users_by_tenant(
        self, 
        db: AsyncSession, 
        *, 
        tenant_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """
        Get all users for a specific tenant.
        
        Args:
            db: Database session
            tenant_id: ID of the tenant
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of TenantUser objects
        """
        query = select(self.model).where(
            self.model.tenant_id == tenant_id,
            self.model.is_deleted.is_(False)
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()
    
    async def get_tenants_by_user(
        self, 
        db: AsyncSession, 
        *, 
        user_id: int,
        skip: int = 0,
        limit: int = 100
    ):
        """
        Get all tenants for a specific user.
        
        Args:
            db: Database session
            user_id: ID of the user
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of TenantUser objects
        """
        query = select(self.model).where(
            self.model.user_id == user_id,
            # self.model.is_deleted.is_(False) # do NOT filter out deleted entries
        ).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()
    
    async def create_tenant_user(
        self, 
        db: AsyncSession, 
        *, 
        obj_in: Union[TenantUserCreate, dict]
    ) -> TenantUser:
        """
        Create a new tenant_user association.
        
        Args:
            db: Database session
            obj_in: TenantUserCreate schema or dict with creation data
            
        Returns:
            Created TenantUser instance
        """
        if isinstance(obj_in, dict):
            # Convert dict to Pydantic model
            obj_in = TenantUserCreate(**obj_in)
        
        return await self.create(db, obj_in=obj_in)
    
    async def update_tenant_user(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        tenant_id: int,
        role: str,
        is_deleted: bool
    ) -> Optional[TenantUser]:
        """
        Update the role of a tenant_user association by user_id and tenant_id.

        Args:
            db: Database session
            user_id: ID of the user
            tenant_id: ID of the tenant
            role: New role value

        Returns:
            Updated TenantUser instance, or None if not found
        """
        db_obj = await self.get_tenant_user(db, user_id=user_id, tenant_id=tenant_id)
        if not db_obj:
            return None

        db_obj.role = role
        db_obj.updated_at = datetime.now()
        db_obj.is_deleted = is_deleted
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

# Create a singleton instance
crud_tenant_users = TenantUserCRUD(TenantUser)