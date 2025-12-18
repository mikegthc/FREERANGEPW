from collections.abc import Sequence

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_db
from src.app.crud.serp import crud_serp_queries
from src.app.models.serp import SerpQuery
from src.app.schemas.serp import SerpQueryCreate, SerpQueryInDB

router = APIRouter()


# Updated endpoint to fetch SERP queries by brief_id instead of project_id
@router.get("/serp_queries/by_brief/{brief_id}", response_model=list[SerpQueryInDB])
async def read_serp_queries_by_brief(
    brief_id: int, db: AsyncSession = Depends(get_db)
) -> Sequence[SerpQuery]:
    serp_queries = await crud_serp_queries.get_by_document(db, document_id=brief_id)
    if not serp_queries:
        raise HTTPException(status_code=404, detail="Serp queries not found for the given brief")
    return serp_queries


# Example POST endpoint (assuming that the SerpQueryCreate schema includes brief_id):
@router.post("/serp_queries/", response_model=SerpQueryInDB)
async def create_serp_query(
    serp_in: SerpQueryCreate, db: AsyncSession = Depends(get_db)
) -> SerpQuery:
    return await crud_serp_queries.create(db, obj_in=serp_in)
