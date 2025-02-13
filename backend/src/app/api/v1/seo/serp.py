from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from app.core.db.database import get_db
from app.models.serp import SerpQuery, SerpEntry, CompetitorPage
from app.schemas.serp import SerpQueryCreate, SerpQueryOut, SerpEntryCreate, SerpEntryOut
from app.schemas.competitor import CompetitorPageCreate, CompetitorPageOut, CompetitorPageUpdate

router = APIRouter(prefix="/seo", tags=["SERP & Competitors"])

@router.get("/serp_queries", response_model=List[SerpQueryOut])
def get_serp_queries(db: Session = Depends(get_db)):
    queries = db.query(SerpQuery).all()
    return queries

@router.post("/serp_queries", response_model=SerpQueryOut, status_code=status.HTTP_201_CREATED)
def create_serp_query(query_data: SerpQueryCreate, db: Session = Depends(get_db)):
    new_query = SerpQuery(
        brief_id=query_data.brief_id,
        query=query_data.query,
        location=query_data.location,
        language=query_data.language,
        device=query_data.device
    )
    db.add(new_query)
    db.commit()
    db.refresh(new_query)
    return new_query

@router.get("/serp_queries/{query_id}/entries", response_model=List[SerpEntryOut])
def get_serp_entries(query_id: int, db: Session = Depends(get_db)):
    entries = db.query(SerpEntry).filter(SerpEntry.serp_query_id == query_id).all()
    return entries

@router.post("/serp_queries/{query_id}/entries", response_model=SerpEntryOut, status_code=status.HTTP_201_CREATED)
def create_serp_entry(query_id: int, entry_data: SerpEntryCreate, db: Session = Depends(get_db)):
    db_query = db.query(SerpQuery).filter(SerpQuery.id == query_id).first()
    if not db_query:
        raise HTTPException(status_code=404, detail="SERP Query not found")
    new_entry = SerpEntry(
        serp_query_id = query_id,
        competitor_page_id = entry_data.competitor_page_id,
        rank = entry_data.rank,
        url = entry_data.url,
        domain = entry_data.domain,
        snippet = entry_data.snippet
    )
    db.add(new_entry)
    db.commit()
    db.refresh(new_entry)
    return new_entry

@router.get("/competitor_pages", response_model=List[CompetitorPageOut])
def get_competitor_pages(db: Session = Depends(get_db)):
    pages = db.query(CompetitorPage).all()
    return pages

@router.post("/competitor_pages", response_model=CompetitorPageOut, status_code=status.HTTP_201_CREATED)
def create_competitor_page(page_data: CompetitorPageCreate, db: Session = Depends(get_db)):
    new_page = CompetitorPage(
        url = page_data.url,
        domain = page_data.domain,
        is_active = page_data.is_active,
        metadata = page_data.metadata
    )
    db.add(new_page)
    db.commit()
    db.refresh(new_page)
    return new_page

@router.put("/competitor_pages/{page_id}", response_model=CompetitorPageOut)
def update_competitor_page(page_id: int, page_data: CompetitorPageUpdate, db: Session = Depends(get_db)):
    db_page = db.query(CompetitorPage).filter(CompetitorPage.id == page_id).first()
    if not db_page:
        raise HTTPException(status_code=404, detail="Competitor page not found")
    if page_data.url is not None:
        db_page.url = page_data.url
    if page_data.domain is not None:
        db_page.domain = page_data.domain
    if page_data.is_active is not None:
        db_page.is_active = page_data.is_active
    if page_data.metadata is not None:
        db_page.metadata = page_data.metadata
    db.commit()
    db.refresh(db_page)
    return db_page
