from fastapi import APIRouter

from src.app.api.v1.login import router as login_router
from src.app.api.v1.logout import router as logout_router
from src.app.api.v1.users import router as users_router
from src.app.api.v1.tasks import router as tasks_router
from src.app.api.v1.seo import router as seo_router

router = APIRouter(prefix="/v1")

@router.get("/health")
async def health_check():
    return {"status": "ok"}

router.include_router(login_router)
router.include_router(logout_router)
router.include_router(users_router)
router.include_router(tasks_router)
router.include_router(seo_router, prefix="/seo")
