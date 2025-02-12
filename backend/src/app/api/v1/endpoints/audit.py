from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.dependencies import get_db, get_current_user
from src.app.crud.audit import entity_audit
from src.app.models.user import User
from src.app.schemas.audit import EntityAuditResponse, EntityAuditListResponse

router = APIRouter()


@router.get("", response_model=EntityAuditListResponse)
async def list_audit_entries(
    *,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    entity_type: str = Query(..., description="Type of entity to get audit entries for"),
    entity_id: int = Query(..., description="ID of the entity to get audit entries for"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Any:
    """List audit entries for an entity."""
    entries = await entity_audit.get_by_entity(
        db=db,
        entity_type=entity_type,
        entity_id=entity_id,
        skip=skip,
        limit=limit,
    )
    total = await entity_audit.count(
        db=db,
        filters=[
            entity_audit.model.entity_type == entity_type,
            entity_audit.model.entity_id == entity_id,
        ],
    )
    return {
        "total": total,
        "items": entries,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    } 