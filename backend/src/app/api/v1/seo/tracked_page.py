from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from app.core.db.database import get_db
from app.models.tracked_page import TrackedPage
from app.models.seo import PageSnapshot
from app.schemas.tracked_page import TrackedPageCreate, TrackedPageOut, TrackedPageUpdate, PageSnapshotCreate, PageSnapshotOut

router = APIRouter(prefix="/seo", tags=["Tracked Pages"])

@router.get("/tracked_pages", response_model=List[TrackedPageOut])
def get_tracked_pages(db: Session = Depends(get_db)):
    pages = db.query(TrackedPage).filter(TrackedPage.is_deleted == False).all()
    return pages

@router.post("/tracked_pages", response_model=TrackedPageOut, status_code=status.HTTP_201_CREATED)
def create_tracked_page(page: TrackedPageCreate, db: Session = Depends(get_db)):
    new_page = TrackedPage(
        brief_id=page.brief_id,
        main_url=page.main_url,
        language=page.language,
        page_type=page.page_type,
        status=page.status,
        kpi_data=page.kpi_data,
        title=page.title,
        description=page.description,
        is_deleted=False
    )
    db.add(new_page)
    db.commit()
    db.refresh(new_page)
    return new_page

@router.put("/tracked_pages/{page_id}", response_model=TrackedPageOut)
def update_tracked_page(page_id: int, page: TrackedPageUpdate, db: Session = Depends(get_db)):
    db_page = db.query(TrackedPage).filter(TrackedPage.id == page_id, TrackedPage.is_deleted == False).first()
    if not db_page:
        raise HTTPException(status_code=404, detail="TrackedPage not found")
    if page.main_url is not None:
        db_page.main_url = page.main_url
    if page.language is not None:
        db_page.language = page.language
    if page.page_type is not None:
        db_page.page_type = page.page_type
    if page.status is not None:
        db_page.status = page.status
    if page.kpi_data is not None:
        db_page.kpi_data = page.kpi_data
    if page.title is not None:
        db_page.title = page.title
    if page.description is not None:
        db_page.description = page.description
    db.commit()
    db.refresh(db_page)
    return db_page

@router.delete("/tracked_pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tracked_page(page_id: int, db: Session = Depends(get_db)):
    db_page = db.query(TrackedPage).filter(TrackedPage.id == page_id, TrackedPage.is_deleted == False).first()
    if not db_page:
        raise HTTPException(status_code=404, detail="TrackedPage not found")
    db_page.is_deleted = True
    db.commit()
    return

@router.post("/tracked_pages/{page_id}/snapshots", response_model=PageSnapshotOut, status_code=status.HTTP_201_CREATED)
def create_page_snapshot(page_id: int, snapshot: PageSnapshotCreate, db: Session = Depends(get_db)):
    db_page = db.query(TrackedPage).filter(TrackedPage.id == page_id, TrackedPage.is_deleted == False).first()
    if not db_page:
        raise HTTPException(status_code=404, detail="TrackedPage not found")
    new_snapshot = PageSnapshot(
        tracked_page_id=page_id,
        scraped_at=snapshot.scraped_at,
        raw_html=snapshot.raw_html,
        page_metadata=snapshot.page_metadata,
        content_hash=snapshot.content_hash
    )
    db.add(new_snapshot)
    db.commit()
    db.refresh(new_snapshot)
    return new_snapshot
