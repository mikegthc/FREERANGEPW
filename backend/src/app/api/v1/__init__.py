"""API v1 router."""

from fastapi import APIRouter

from src.app.api.v1.metrics import router as metrics_router

# Create the main v1 router
router = APIRouter()

# Import all routers after creating the main router
from fastapi import Depends
from fastapi_limiter.depends import RateLimiter

from src.app.api.v1.health import router as health_router
from src.app.api.v1.login import router as login_router
from src.app.api.v1.logout import router as logout_router
from src.app.api.v1.oauth import router as oauth_router
from src.app.api.v1.performance import router as performance_router
from src.app.api.v1.seo import router as seo_router
from src.app.api.v1.tasks import router as tasks_router
from src.app.api.v1.users import router as users_router
from src.app.api.v1.version import router as version_router

# Health routes
router.include_router(health_router, prefix="/health")

# Auth routes
router.include_router(version_router, prefix="/version")
router.include_router(
    login_router,
    prefix="/login",
    tags=["auth"],
    dependencies=[Depends(RateLimiter(times=500, minutes=1))],
)
router.include_router(logout_router, prefix="/logout", tags=["auth"])
router.include_router(users_router, prefix="/users", tags=["users"])
router.include_router(
    oauth_router,
    prefix="/auth",
    tags=["auth"],
    dependencies=[Depends(RateLimiter(times=15, minutes=1))],
)

# Task routes
router.include_router(tasks_router, prefix="/tasks", tags=["tasks"])

# Metrics route
router.include_router(metrics_router, prefix="/metrics", tags=["metrics"])

# SEO routes
router.include_router(seo_router, prefix="/seo", tags=["seo"])

# Performance routes
router.include_router(performance_router, prefix="/performance", tags=["performance"])
