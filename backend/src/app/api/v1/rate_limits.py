from typing import Annotated, List

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db.database import get_db
from ...crud.crud_rate_limit import crud_rate_limits
from ...crud.crud_tier import crud_tiers
from ...schemas.rate_limit import RateLimitCreate, RateLimitUpdate

router = APIRouter(tags=["rate-limits"])


@router.post("/tiers/{tier_name}/rate-limits")
async def create_rate_limit(
    request: Request, tier_name: str, rate_limit: RateLimitCreate, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict:
    """Create a new rate limit for a tier."""
    tier = await crud_tiers.get_by_name(db=db, name=tier_name)
    rate_limit_data = rate_limit.model_dump()
    rate_limit_data["tier_id"] = tier["id"]
    return await crud_rate_limits.create(db=db, obj_in=rate_limit_data)


@router.get("/tiers/{tier_name}/rate-limits", response_model=List[dict])
async def read_rate_limits(
    request: Request,
    tier_name: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = 1,
    items_per_page: int = 10,
) -> List[dict]:
    """Get all rate limits for a tier."""
    tier = await crud_tiers.get_by_name(db=db, name=tier_name)
    skip = (page - 1) * items_per_page
    return await crud_rate_limits.get_by_tier(
        db=db, tier_id=tier["id"], skip=skip, limit=items_per_page
    )


@router.get("/tiers/{tier_name}/rate-limits/{id}")
async def read_rate_limit(
    request: Request, tier_name: str, id: int, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict:
    """Get a rate limit by ID."""
    tier = await crud_tiers.get_by_name(db=db, name=tier_name)
    return await crud_rate_limits.get_by_tier_and_id(db=db, tier_id=tier["id"], id=id)


@router.put("/tiers/{tier_name}/rate-limits/{id}")
async def update_rate_limit(
    request: Request,
    tier_name: str,
    id: int,
    rate_limit: RateLimitUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict:
    """Update a rate limit."""
    tier = await crud_tiers.get_by_name(db=db, name=tier_name)
    db_rate_limit = await crud_rate_limits.get_by_tier_and_id(
        db=db, tier_id=tier["id"], id=id
    )
    return await crud_rate_limits.update(
        db=db, db_obj=db_rate_limit, obj_in=rate_limit
    )


@router.delete("/tiers/{tier_name}/rate-limits/{id}")
async def delete_rate_limit(
    request: Request, tier_name: str, id: int, db: Annotated[AsyncSession, Depends(get_db)]
) -> dict[str, str]:
    """Delete a rate limit."""
    tier = await crud_tiers.get_by_name(db=db, name=tier_name)
    db_rate_limit = await crud_rate_limits.get_by_tier_and_id(
        db=db, tier_id=tier["id"], id=id
    )
    await crud_rate_limits.delete(db=db, id=db_rate_limit["id"])
    return {"message": "Rate limit deleted successfully"}
