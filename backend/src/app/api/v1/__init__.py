from fastapi import APIRouter

from src.app.api.v1.endpoints.audit import router as audit_router
from src.app.api.v1.login import router as login_router
from src.app.api.v1.logout import router as logout_router
from src.app.api.v1.users import router as users_router
from src.app.api.v1.posts import router as posts_router
from src.app.api.v1.tasks import router as tasks_router
from src.app.api.v1.seo import router as seo_router

router = APIRouter(prefix="/v1")
router.include_router(login_router)
router.include_router(logout_router)
router.include_router(users_router)
router.include_router(posts_router)
router.include_router(tasks_router)
router.include_router(seo_router, prefix="/seo")
router.include_router(audit_router, prefix="/audit", tags=["audit"])
