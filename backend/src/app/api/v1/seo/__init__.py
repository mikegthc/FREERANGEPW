from fastapi import APIRouter

from .brief import router as brief_router
from .tenant import router as tenant_router
from .tracked_page import router as tracked_page_router
from .keyword import router as keyword_router
from .brief_keyword import router as brief_keyword_router
from .tenant_user import router as tenant_user_router
from .competitor_analysis import router as competitor_analysis_router

router = APIRouter()

router.include_router(tenant_router, prefix="/tenants", tags=["tenants"])
router.include_router(tenant_user_router, prefix="/tenant-users", tags=["tenant-users"])
router.include_router(brief_router, prefix="/briefs", tags=["briefs"])
router.include_router(tracked_page_router, prefix="/tracked-pages", tags=["tracked-pages"])
router.include_router(keyword_router, prefix="/keywords", tags=["keywords"])
router.include_router(brief_keyword_router, prefix="/brief-keywords", tags=["brief-keywords"])
router.include_router(competitor_analysis_router, prefix="/briefs", tags=["competitors"])