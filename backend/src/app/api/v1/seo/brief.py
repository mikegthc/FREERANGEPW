from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from app.core.db.database import get_db
from app.models.brief import Brief
from app.schemas.brief import BriefCreate, BriefOut, BriefUpdate

router = APIRouter(prefix="/seo/briefs", tags=["Briefs"])

@router.get("", response_model=List[BriefOut])
def get_briefs(db: Session = Depends(get_db)):
    briefs = db.query(Brief).filter(Brief.is_deleted == False).all()
    return briefs

@router.post("", response_model=BriefOut, status_code=status.HTTP_201_CREATED)
def create_brief(brief: BriefCreate, db: Session = Depends(get_db)):
    new_brief = Brief(
        project_id=brief.project_id,
        focus_keyword_id=brief.focus_keyword_id,
        title=brief.title,
        status=brief.status,
        priority=brief.priority,
        due_date=brief.due_date,
        brief_metadata=brief.brief_metadata,
        is_deleted=False
    )
    db.add(new_brief)
    db.commit()
    db.refresh(new_brief)
    return new_brief

@router.put("/{brief_id}", response_model=BriefOut)
def update_brief(brief_id: int, brief: BriefUpdate, db: Session = Depends(get_db)):
    db_brief = db.query(Brief).filter(Brief.id == brief_id, Brief.is_deleted == False).first()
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
    if brief.focus_keyword_id is not None:
        db_brief.focus_keyword_id = brief.focus_keyword_id
    db.commit()
    db.refresh(db_brief)
    return db_brief

@router.delete("/{brief_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_brief(brief_id: int, db: Session = Depends(get_db)):
    db_brief = db.query(Brief).filter(Brief.id == brief_id, Brief.is_deleted == False).first()
    if not db_brief:
        raise HTTPException(status_code=404, detail="Brief not found")
    db_brief.is_deleted = True
    db.commit()
    return
