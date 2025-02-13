from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from app.core.db.database import get_db
from app.models.tenant import Tenant
from app.schemas.tenant import TenantCreate, TenantOut, TenantUpdate

router = APIRouter(prefix="/seo", tags=["Tenants"])

@router.get("/tenants", response_model=List[TenantOut])
def get_tenants(db: Session = Depends(get_db)):
    tenants = db.query(Tenant).filter(Tenant.is_deleted == False).all()
    return tenants

@router.post("/tenants", response_model=TenantOut, status_code=status.HTTP_201_CREATED)
def create_tenant(tenant: TenantCreate, db: Session = Depends(get_db)):
    new_tenant = Tenant(name=tenant.name, domain=tenant.domain)
    db.add(new_tenant)
    db.commit()
    db.refresh(new_tenant)
    return new_tenant

@router.put("/tenants/{tenant_id}", response_model=TenantOut)
def update_tenant(tenant_id: int, tenant: TenantUpdate, db: Session = Depends(get_db)):
    db_tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted == False).first()
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if tenant.name is not None:
        db_tenant.name = tenant.name
    if tenant.domain is not None:
        db_tenant.domain = tenant.domain
    db.commit()
    db.refresh(db_tenant)
    return db_tenant

@router.delete("/tenants/{tenant_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tenant(tenant_id: int, db: Session = Depends(get_db)):
    db_tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted == False).first()
    if not db_tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    db_tenant.is_deleted = True
    db.commit()
    return
