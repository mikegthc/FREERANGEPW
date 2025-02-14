"""API v1 router."""
from fastapi import APIRouter

# Import all routers
from src.app.api.v1.login import router as login_router
from src.app.api.v1.logout import router as logout_router
from src.app.api.v1.users import router as users_router
from src.app.api.v1.seo.brief import router as brief_router
from src.app.api.v1.seo.brief_section import router as brief_section_router
from src.app.api.v1.seo.project import router as project_router
from src.app.api.v1.seo.serp import router as serp_router
from src.app.api.v1.seo.tenant import router as tenant_router
from src.app.api.v1.seo.tracked_page import router as tracked_page_router

# Create the main v1 router
router = APIRouter()

# Include all sub-routers
router.include_router(login_router, prefix="/login", tags=["auth"])  # Changed to match the test paths
router.include_router(logout_router, prefix="/logout", tags=["auth"])
router.include_router(users_router, prefix="/users", tags=["users"])

# SEO routes
router.include_router(tenant_router, prefix="/seo/tenants", tags=["seo"])
router.include_router(project_router, prefix="/seo/projects", tags=["seo"])
router.include_router(tracked_page_router, prefix="/seo/tracked-pages", tags=["seo"])
router.include_router(brief_router, prefix="/seo/briefs", tags=["seo"])
router.include_router(brief_section_router, prefix="/seo/brief-sections", tags=["seo"])
router.include_router(serp_router, prefix="/seo/serp", tags=["seo"])
