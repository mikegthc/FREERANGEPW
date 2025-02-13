from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud.brief import brief, brief_section
from src.app.models.user import User
from src.app.schemas.brief import (
    BriefCreate,
    BriefUpdate,
    BriefResponse,
    BriefListResponse,
    BriefSectionCreate,
    BriefSectionUpdate,
    BriefSectionResponse,
    BriefSectionListResponse,
)

router = APIRouter()


@router.post("/briefs/", response_model=BriefResponse)
async def create_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_in: BriefCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Create new brief."""
    brief_obj = await brief.create_with_owner(
        db=db, obj_in=brief_in, owner_id=current_user.id
    )
    return brief_obj


@router.get("/briefs/", response_model=BriefListResponse)
async def list_briefs(
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    project_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Retrieve briefs."""
    if project_id is not None:
        briefs = await brief.get_by_project(
            db=db, project_id=project_id, skip=skip, limit=limit
        )
    else:
        briefs = await brief.get_multi_by_owner(
            db=db, owner_id=current_user.id, skip=skip, limit=limit
        )
    total = await brief.count(db=db)
    return {
        "items": briefs,
        "total": total,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/briefs/{brief_id}", response_model=BriefResponse)
async def get_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get brief by ID."""
    brief_obj = await brief.get(db=db, id=brief_id)
    if not brief_obj:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief_obj


@router.put("/briefs/{brief_id}", response_model=BriefResponse)
async def update_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    brief_in: BriefUpdate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Update brief."""
    brief_obj = await brief.get(db=db, id=brief_id)
    if not brief_obj:
        raise HTTPException(status_code=404, detail="Brief not found")
    if brief_obj.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    brief_obj = await brief.update(
        db=db,
        db_obj=brief_obj,
        obj_in=brief_in,
        updated_by_id=current_user.id,
    )
    return brief_obj


@router.delete("/briefs/{brief_id}")
async def delete_brief(
    *,
    db: AsyncSession = Depends(get_db),
    brief_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Delete brief."""
    brief_obj = await brief.get(db=db, id=brief_id)
    if not brief_obj:
        raise HTTPException(status_code=404, detail="Brief not found")
    if brief_obj.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    await brief.delete(db=db, id=brief_id)
    return {"status": "success"}


# Brief Section endpoints
@router.post("/brief-sections/", response_model=BriefSectionResponse)
async def create_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    section_in: BriefSectionCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Create new brief section."""
    section = await brief_section.create_with_owner(
        db=db, obj_in=section_in, owner_id=current_user.id
    )
    return section


@router.get("/brief-sections/", response_model=BriefSectionListResponse)
async def list_brief_sections(
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    brief_id: int = Query(None),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Retrieve brief sections."""
    if brief_id:
        sections = await brief_section.get_by_brief(
            db=db, brief_id=brief_id, skip=skip, limit=limit
        )
    else:
        sections = await brief_section.get_multi_by_owner(
            db=db, owner_id=current_user.id, skip=skip, limit=limit
        )
    total = await brief_section.count(db=db)
    return {
        "items": sections,
        "total": total,
        "page": skip // limit + 1,
        "size": limit,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/brief-sections/{section_id}", response_model=BriefSectionResponse)
async def get_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    section_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get brief section by ID."""
    section = await brief_section.get(db=db, id=section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    return section


@router.put("/brief-sections/{section_id}", response_model=BriefSectionResponse)
async def update_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    section_id: int,
    section_in: BriefSectionUpdate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Update brief section."""
    section = await brief_section.get(db=db, id=section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    if section.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    section = await brief_section.update(
        db=db,
        db_obj=section,
        obj_in=section_in,
        updated_by_id=current_user.id,
    )
    return section


@router.delete("/brief-sections/{section_id}")
async def delete_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    section_id: int,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Delete brief section."""
    section = await brief_section.get(db=db, id=section_id)
    if not section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    if section.created_by_id != current_user.id and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    await brief_section.delete(db=db, id=section_id)
    return {"status": "success"} 