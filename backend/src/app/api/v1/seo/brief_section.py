from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_current_user
from src.app.core.db.database import get_db
from src.app.crud import crud_brief_sections
from src.app.models import BriefSection, User
from src.app.schemas.brief import BriefSectionCreate, BriefSectionRead, BriefSectionResponse, BriefSectionUpdate

router = APIRouter()


@router.post("/", response_model=BriefSectionRead)
async def create_brief_section(
    brief_section_in: BriefSectionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> BriefSection:
    """Create a new brief section."""
    # Create the brief section
    db_brief_section = await crud_brief_sections.create(db, obj_in=brief_section_in)

    return db_brief_section


@router.get("/{brief_section_id}", response_model=BriefSectionResponse)
async def read_brief_section(
    brief_section_id: int, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> BriefSection:
    """Get brief section by ID."""
    db_brief_section = await crud_brief_sections.get(db, id=brief_section_id)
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
    brief_section_in: BriefSectionUpdate,
    current_user: User = Depends(get_current_user),
) -> BriefSection:
    """Update a brief section."""
    db_brief_section = await crud_brief_sections.get(db, id=brief_section_id)
    if not db_brief_section:
        raise HTTPException(status_code=404, detail="Brief section not found")

    # Only superusers or users explicitly associated with the tenant can update brief sections
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    return await crud_brief_sections.update(db=db, db_obj=db_brief_section, obj_in=brief_section_in)


@router.delete("/{brief_section_id}", response_model=BriefSectionResponse)
async def delete_brief_section(
    *, db: AsyncSession = Depends(get_db), brief_section_id: int, current_user: User = Depends(get_current_user)
) -> BriefSection | None:
    """Delete a brief section."""
    db_brief_section = await crud_brief_sections.get(db, id=brief_section_id)
    if not db_brief_section:
        raise HTTPException(status_code=404, detail="Brief section not found")

    # Only superusers or users explicitly associated with the tenant can delete brief sections
    if not current_user.is_superuser:
        # TODO: Add tenant-user association check here
        raise HTTPException(status_code=403, detail="Not enough permissions")

    return await crud_brief_sections.delete(db=db, id=brief_section_id)
