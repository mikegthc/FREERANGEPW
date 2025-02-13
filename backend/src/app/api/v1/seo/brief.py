from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from src.app.core.db.database import get_db
from src.app.models.seo import Brief
from src.app.schemas.brief import BriefCreate, BriefResponse, BriefUpdate

router = APIRouter(tags=["Briefs"])

@router.get("", response_model=List[BriefResponse])
def get_briefs(db: Session = Depends(get_db)):
    briefs = db.query(Brief).filter(Brief.is_deleted == False).all()
    return briefs

@router.post("", response_model=BriefResponse, status_code=status.HTTP_201_CREATED)
def create_brief(brief: BriefCreate, db: Session = Depends(get_db)):
    new_brief = Brief(
        project_id=brief.project_id,
        title=brief.title,
        description=brief.description,
        status=brief.status,
        priority=brief.priority,
        due_date=brief.due_date,
        focus_keyword=brief.focus_keyword,
        brief_metadata=brief.brief_metadata,
        is_deleted=brief.is_deleted,
        sections=[]
    )
    db.add(new_brief)
    db.commit()
    db.refresh(new_brief)
    return new_brief

@router.put("/{brief_id}", response_model=BriefResponse)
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
    if brief.focus_keyword is not None:
        db_brief.focus_keyword = brief.focus_keyword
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
