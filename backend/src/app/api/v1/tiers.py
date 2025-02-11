from typing import Annotated, List

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db.database import get_db
from ...crud.crud_tier import crud_tiers
from ...schemas.tier import TierCreate, TierUpdate

router = APIRouter(tags=["tiers"])


@router.post("/")
async def create_tier(
    request: Request, tier: TierCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict:
    """Create a new tier."""
    return await crud_tiers.create(db=db, obj_in=tier)


@router.get("/", response_model=List[dict])
async def read_tiers(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)], page: int = 1, items_per_page: int = 10
) -> List[dict]:
    """Get all tiers."""
    skip = (page - 1) * items_per_page
    return await crud_tiers.get_multi(db=db, skip=skip, limit=items_per_page)


@router.get("/{name}")
async def read_tier(request: Request, name: str, db: Annotated[AsyncSession, Depends(get_db)]) -> dict:
    """Get a tier by name."""
    return await crud_tiers.get_by_name(db=db, name=name)


@router.put("/{name}")
async def update_tier(
    request: Request, values: TierUpdate, name: str, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict:
    """Update a tier."""
    tier = await crud_tiers.get_by_name(db=db, name=name)
    return await crud_tiers.update(db=db, db_obj=tier, obj_in=values)


@router.delete("/{name}")
async def erase_tier(request: Request, name: str, db: Annotated[AsyncSession, Depends(get_db)]) -> dict[str, str]:
    """Delete a tier."""
    tier = await crud_tiers.get_by_name(db=db, name=name)
    await crud_tiers.delete(db=db, id=tier["id"])
    return {"message": f"Tier {name} deleted successfully"}
