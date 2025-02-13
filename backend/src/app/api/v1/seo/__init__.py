from fastapi import APIRouter

from .tenant import router as tenant_router
from .project import router as project_router
from .tracked_page import router as tracked_page_router
from .brief import router as brief_router
from .brief_section import router as brief_section_router
from .serp import router as serp_router
from ..endpoints.keywords import router as keyword_router

router = APIRouter()

router.include_router(tenant_router, prefix="/tenants", tags=["tenants"])
router.include_router(project_router, prefix="/projects", tags=["projects"])
router.include_router(tracked_page_router, prefix="/tracked-pages", tags=["tracked-pages"])
router.include_router(brief_router, prefix="/briefs", tags=["briefs"])
router.include_router(brief_section_router, prefix="/brief-sections", tags=["brief-sections"])
router.include_router(keyword_router, tags=["keywords"])
router.include_router(serp_router, tags=["serp"])