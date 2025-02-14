from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.api.dependencies import get_current_user
from src.app.crud import brief_section as brief_section_crud
from src.app.models import User
from src.app.schemas.brief import BriefSectionCreate, BriefSectionRead, BriefSectionResponse

router = APIRouter()


@router.post("/", response_model=BriefSectionRead)
async def create_brief_section(
    brief_section_in: BriefSectionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BriefSectionRead:
    """Create a new brief section."""
    # Create the brief section
    db_brief_section = await brief_section_crud.create(
        db,
        obj_in=brief_section_in,
        user_id=current_user.id
    )

    return db_brief_section


@router.get("/{brief_section_id}", response_model=BriefSectionResponse)
async def read_brief_section(
    brief_section_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> BriefSectionResponse:
    """
    Get brief section by ID.
    """
    db_brief_section = await brief_section_crud.get(db, id=brief_section_id)
    if not db_brief_section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    
    # Only superusers or users explicitly associated with the tenant can view brief sections
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return db_brief_section


@router.put("/{brief_section_id}", response_model=BriefSectionResponse)
async def update_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    brief_section_id: int,
    brief_section_in: BriefSectionCreate,
    current_user: User = Depends(get_current_user)
) -> BriefSectionResponse:
    """
    Update a brief section.
    """
    db_brief_section = await brief_section_crud.get(db, id=brief_section_id)
    if not db_brief_section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    
    # Only superusers or users explicitly associated with the tenant can update brief sections
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief_section_crud.update(
        db=db,
        db_obj=db_brief_section,
        obj_in=brief_section_in,
        user_id=current_user.id
    )


@router.delete("/{brief_section_id}", response_model=BriefSectionResponse)
async def delete_brief_section(
    *,
    db: AsyncSession = Depends(get_db),
    brief_section_id: int,
    current_user: User = Depends(get_current_user)
) -> BriefSectionResponse:
    """
    Delete a brief section.
    """
    db_brief_section = await brief_section_crud.get(db, id=brief_section_id)
    if not db_brief_section:
        raise HTTPException(status_code=404, detail="Brief section not found")
    
    # Only superusers or users explicitly associated with the tenant can delete brief sections
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")
    
    return await brief_section_crud.remove(db=db, id=brief_section_id, user_id=current_user.id)
