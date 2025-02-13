import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import _AsyncGeneratorContextManager, asynccontextmanager
from typing import Any, AsyncGenerator, Callable, Optional
from typing import TypeVar, _SpecialGenericAlias

import anyio
import fastapi
import redis.asyncio as redis
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend

from ..api.dependencies import get_current_superuser
from ..middleware.client_cache_middleware import ClientCacheMiddleware
from ..models import *
from .config import settings
from .db.database import Base, get_db
from .db.database import engine
from .utils import cache, queue
from ..models.user import User
from ..models.tenant import Tenant
from ..models.project import Project
from ..models.tracked_page import TrackedPage
from ..models.seo import Brief, BriefSection

logger = logging.getLogger(__name__)


# -------------- database --------------
async def create_tables() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# -------------- cache --------------
async def create_redis_cache_pool() -> None:
    """Create Redis cache pool."""
    await cache.initialize(settings.REDIS_CACHE_URL)


async def close_redis_cache_pool() -> None:
    """Close Redis cache pool."""
    await cache.client.aclose()


# -------------- queue --------------
async def create_redis_queue_pool() -> None:
    """Create Redis queue pool."""
    await queue.initialize(settings.REDIS_QUEUE_HOST, settings.REDIS_QUEUE_PORT)


async def close_redis_queue_pool() -> None:
    """Close Redis queue pool."""
    await queue.pool.aclose()


# -------------- application --------------
async def set_threadpool_tokens(number_of_tokens: int = 100) -> None:
    limiter = anyio.to_thread.current_default_thread_limiter()
    limiter.total_tokens = number_of_tokens


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handle startup and shutdown events.
    """
    try:
        # Create Redis pools
        await create_redis_cache_pool()
        await create_redis_queue_pool()

        # Set initialization flag
        app.state.initialization_complete = True

        yield

    finally:
        # Close Redis pools
        await close_redis_cache_pool()
        await close_redis_queue_pool()

        # Close SQLAlchemy engine
        await engine.dispose()


def create_app() -> FastAPI:
    """Create FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    # Set CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Import and include routers
    from ..api import router
    app.include_router(router, prefix="/api")

    return app


class AdminAuth(AuthenticationBackend):
    """SQLAdmin authentication backend."""
    
    async def login(self, request: Request) -> bool:
        """Login handler."""
        form = await request.form()
        username, password = form["username"], form["password"]
        
        # Get database session
        async for db in get_db():
            try:
                # Try to authenticate user
                user = await get_current_superuser(
                    current_user=await get_current_user(
                        token=password,  # Using password as token for simplicity
                        db=db
                    )
                )
                # Store in session
                request.session.update({"token": password})
                return True
            except Exception:
                return False
        return False

    async def logout(self, request: Request) -> bool:
        """Logout handler."""
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> Optional[RedirectResponse]:
        """Authentication handler."""
        token = request.session.get("token")
        if not token:
            return RedirectResponse(request.url_for("admin:login"), status_code=302)
        
        # Get database session
        async for db in get_db():
            try:
                # Verify the user is a superuser
                await get_current_superuser(
                    current_user=await get_current_user(
                        token=token,
                        db=db
                    )
                )
                return None
            except Exception:
                return RedirectResponse(request.url_for("admin:login"), status_code=302)
        
        return RedirectResponse(request.url_for("admin:login"), status_code=302)


# -------------- Admin Views --------------
class UserAdmin(ModelView, model=User):
    """Admin interface for User model."""
    column_list = [User.id, User.email, User.username, User.name, User.is_active, User.is_superuser]
    column_searchable_list = [User.email, User.username, User.name]
    column_sortable_list = [User.id, User.email, User.username, User.name]
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

class TenantAdmin(ModelView, model=Tenant):
    """Admin interface for Tenant model."""
    column_list = [Tenant.id, Tenant.name, Tenant.description]
    column_searchable_list = [Tenant.name]
    column_sortable_list = [Tenant.id, Tenant.name]

class ProjectAdmin(ModelView, model=Project):
    """Admin interface for Project model."""
    column_list = [Project.id, Project.name, Project.description, Project.tenant_id]
    column_searchable_list = [Project.name]
    column_sortable_list = [Project.id, Project.name]

class TrackedPageAdmin(ModelView, model=TrackedPage):
    """Admin interface for TrackedPage model."""
    column_list = [TrackedPage.id, TrackedPage.main_url, TrackedPage.title, TrackedPage.tenant_id, TrackedPage.brief_id]
    column_searchable_list = [TrackedPage.main_url, TrackedPage.title]
    column_sortable_list = [TrackedPage.id, TrackedPage.main_url, TrackedPage.tenant_id]

class BriefAdmin(ModelView, model=Brief):
    """Admin interface for Brief model."""
    column_list = [Brief.id, Brief.title, Brief.status, Brief.priority, Brief.due_date]
    column_searchable_list = [Brief.title]
    column_sortable_list = [Brief.id, Brief.title, Brief.status, Brief.priority, Brief.due_date]

class BriefSectionAdmin(ModelView, model=BriefSection):
    """Admin interface for BriefSection model."""
    column_list = [BriefSection.id, BriefSection.name, BriefSection.content, BriefSection.brief_id]
    column_searchable_list = [BriefSection.name, BriefSection.content]
    column_sortable_list = [BriefSection.id, BriefSection.name]


def setup_admin(app: FastAPI) -> Admin:
    """Set up admin interface."""
    authentication_backend = AdminAuth(secret_key=settings.SECRET_KEY)
    admin = Admin(
        app,
        engine,
        authentication_backend=authentication_backend,
        title=f"{settings.APP_NAME} Admin",
    )

    # Add model views
    admin.add_view(UserAdmin)
    admin.add_view(TenantAdmin)
    admin.add_view(ProjectAdmin)
    admin.add_view(TrackedPageAdmin)
    admin.add_view(BriefAdmin)
    admin.add_view(BriefSectionAdmin)

    return admin


def setup_app(app: FastAPI) -> None:
    """Set up application."""
    # Set up admin interface
    setup_admin(app)
