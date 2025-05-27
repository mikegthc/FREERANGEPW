from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.crud.serp import serp_query
from app.models.serp import SerpQuery
from app.schemas.serp import SerpQueryCreate, SerpQueryInDB

router = APIRouter()


# Updated endpoint to fetch SERP queries by brief_id instead of project_id
@router.get("/serp_queries/by_brief/{brief_id}", response_model=list[SerpQueryInDB])
async def read_serp_queries_by_brief(brief_id: int, db: Session = Depends(get_db)) -> list[SerpQuery]:
    serp_queries = serp_query.get_by_brief(db, brief_id=brief_id)
    if not serp_queries:
        raise HTTPException(status_code=404, detail="Serp queries not found for the given brief")
    return serp_queries


# Example POST endpoint (assuming that the SerpQueryCreate schema includes brief_id):
@router.post("/serp_queries/", response_model=SerpQueryInDB)
async def create_serp_query(serp_in: SerpQueryCreate, db: Session = Depends(get_db)) -> SerpQuery:
    return serp_query.create(db, obj_in=serp_in)
