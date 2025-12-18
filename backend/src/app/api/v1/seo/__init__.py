from fastapi import APIRouter

from .brief import router as brief_router
from .brief_keyword import router as brief_keyword_router
from .competitor_analysis import router as competitor_analysis_router
from .competitor_analysis_standalone import router as competitor_analysis_standalone_router
from .content_optimization import router as content_optimization_router
from .document import router as document_router
from .keyword import router as keyword_router
from .keyword_analysis import router as keyword_analysis_router
from .project import router as project_router
from .tenant import router as tenant_router
from .tenant_user import router as tenant_user_router
from .tracked_page import router as tracked_page_router

router = APIRouter()

router.include_router(brief_router, prefix="/briefs", tags=["briefs"])
router.include_router(competitor_analysis_router, prefix="/briefs", tags=["competitors"])
router.include_router(content_optimization_router, prefix="/content-optimizations", tags=["content-optimizations"])
router.include_router(project_router, prefix="/projects", tags=["projects"])
router.include_router(document_router, prefix="/documents", tags=["documents"])
router.include_router(brief_keyword_router, prefix="/keywords", tags=["keywords"])
router.include_router(tenant_router, prefix="/tenants", tags=["tenants"])
router.include_router(tenant_user_router, prefix="/tenant-users", tags=["tenant-users"])
router.include_router(tracked_page_router, prefix="/tracked-pages", tags=["tracked-pages"])
# Standalone analysis endpoints
router.include_router(
    keyword_analysis_router, prefix="/keyword-analyses", tags=["keyword-analyses"]
)
router.include_router(
    competitor_analysis_standalone_router,
    prefix="/competitor-analyses",
    tags=["competitor-analyses"],
)
# router.include_router(keyword_router, prefix="/keywords", tags=["keywords"])
