from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from src.app.core.db.database import get_db
from src.app.models.seo import Brief
from src.app.schemas.brief import BriefCreate, BriefResponse, BriefUpdate
from src.app.core.dependencies import get_current_user
from src.app.models.user import User
from src.app.crud.brief import BriefCRUD

router = APIRouter(tags=["Briefs"])

brief_crud = BriefCRUD(Brief)

@router.get("", response_model=List[BriefResponse])
async def get_briefs(db: AsyncSession = Depends(get_db)):
    """Get all briefs."""
    stmt = select(Brief).where(Brief.is_deleted == False)
    result = await db.execute(stmt)
    return result.scalars().all()

@router.get("/{brief_id}", response_model=BriefResponse)
async def get_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Get a brief by ID."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    return brief

@router.post("", response_model=BriefResponse, status_code=status.HTTP_201_CREATED)
async def create_brief(
    brief: BriefCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new brief."""
    new_brief = await brief_crud.create_with_owner(
        db=db,
        obj_in=brief,
        owner_id=current_user.id
    )
    return new_brief

@router.put("/{brief_id}", response_model=BriefResponse)
async def update_brief(brief_id: int, brief: BriefUpdate, db: AsyncSession = Depends(get_db)):
    """Update a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    if brief.title is not None:
        db_brief.title = brief.title
    if brief.status is not None:
        db_brief.status = brief.status
    if brief.priority is not None:
        db_brief.priority = brief.priority
    if brief.due_date is not None:
        db_brief.due_date = brief.due_date
    if brief.brief_metadata is not None:
        db_brief.brief_metadata = brief.brief_metadata
    if brief.focus_keyword is not None:
        db_brief.focus_keyword = brief.focus_keyword
    
    await db.commit()
    await db.refresh(db_brief)
    return db_brief

@router.delete("/{brief_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_brief(brief_id: int, db: AsyncSession = Depends(get_db)):
    """Delete a brief."""
    stmt = select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False)
    result = await db.execute(stmt)
    db_brief = result.scalar_one_or_none()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    
    db_brief.is_deleted = True
    await db.commit()
    return
