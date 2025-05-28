"""Version API endpoints."""

from fastapi import APIRouter

from src.app.core.config import settings

router = APIRouter()


@router.get("", response_model=dict)
async def get_version() -> dict[str, str]:
    """Return the backend version and build date."""
    return {"version": settings.VERSION, "build": settings.BUILD}
