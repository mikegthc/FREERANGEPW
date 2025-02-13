from typing import Optional
import logging

from fastapi import FastAPI, Request
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import relationship, selectinload

from src.app.core.security import verify_token, TokenType, create_access_token
from src.app.models.user import User
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.project import Project
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import Brief, BriefSection
from src.app.core.db.database import engine, async_session
from src.app.crud.crud_users import crud_users
from src.app.core.config import settings


logger = logging.getLogger(__name__)


class AdminAuth(AuthenticationBackend):
    """Admin authentication backend that uses JWT tokens.
    
    This class handles authentication for the admin interface, ensuring that:
    1. Only superusers can access the admin interface
    2. Tokens are properly verified and managed
    3. Sessions are handled securely
    """
    
    async def login(self, request: Request) -> bool:
        """Authenticate a user for admin access.
        
        Args:
            request: The incoming request containing login form data
            
        Returns:
            bool: True if authentication succeeds, False otherwise
        """
        try:
            form = await request.form()
            username, password = form["username"], form["password"]
            
            logger.info(f"Admin login attempt for user: {username}")
            
            async with async_session() as session:
                try:
                    user = await crud_users.authenticate(session, email=username, password=password)
                    if not user:
                        logger.warning(f"Authentication failed for user: {username}")
                        return False
                    
                    if not user.is_superuser:
                        logger.warning(f"User {username} is not a superuser")
                        return False
                    
                    # Create access token
                    token = create_access_token(user.id)
                    request.session.update({"token": token, "user_id": user.id})
                    logger.info(f"Admin login successful for user: {username}")
                    return True
                except Exception as e:
                    logger.error(f"Database error during admin login: {str(e)}")
                    return False
        except Exception as e:
            logger.error(f"Unexpected error during admin login: {str(e)}")
            return False

    async def logout(self, request: Request) -> bool:
        """Log out a user from the admin interface.
        
        Args:
            request: The incoming request
            
        Returns:
            bool: True if logout succeeds
        """
        try:
            request.session.clear()
            return True
        except Exception as e:
            logger.error(f"Error during admin logout: {str(e)}")
            return False

    async def authenticate(self, request: Request) -> Optional[bool]:
        """Verify that a user has valid admin access.
        
        Args:
            request: The incoming request
            
        Returns:
            Optional[bool]: True if authenticated, False if not, None on error
        """
        try:
            token = request.session.get("token")
            if not token:
                logger.warning("No token found in session")
                return False
                
            async with async_session() as session:
                try:
                    token_data = await verify_token(token, TokenType.ACCESS, session)
                    if not token_data:
                        logger.warning("Invalid or expired token")
                        return False
                    
                    # Verify user is still a superuser
                    user = await crud_users.get(session, id=int(token_data.user_id))
                    if not user:
                        logger.warning(f"User not found for ID: {token_data.user_id}")
                        return False
                    
                    if not user.is_superuser:
                        logger.warning(f"User {user.email} is not a superuser")
                        return False
                    
                    return True
                except ValueError as e:
                    logger.error(f"Token validation error: {str(e)}")
                    return False
                except Exception as e:
                    logger.error(f"Database error during authentication: {str(e)}")
                    return False
        except Exception as e:
            logger.error(f"Unexpected error during authentication: {str(e)}")
            return False


# Define ModelViews
class UserAdmin(ModelView, model=User):
    """Admin interface for User model.
    
    Displays user information including:
    - Basic user details (email, username, name)
    - Status flags (active, superuser)
    - Role information
    - Related tenants
    - Count of assigned briefs
    """
    column_list = [
        User.id,
        User.email,
        User.username,
        User.name,
        User.is_active,
        User.is_superuser,
        User.role,
        'tenant_users',  # Changed from 'tenants' to 'tenant_users'
        'assigned_briefs_count',
    ]
    column_searchable_list = [User.email, User.username, User.name]
    column_sortable_list = [
        User.id,
        User.email,
        User.username,
        User.name,
        User.is_active,
        User.is_superuser,
        User.role,
    ]
    column_default_sort = ("id", True)
    column_formatters = {
        'tenant_users': lambda m, a: ", ".join([f"{tu.tenant.name} ({tu.tenant.domain})" for tu in (m.tenant_users or [])]) or "-",
        'assigned_briefs_count': lambda m, a: str(len(m.assigned_briefs)) if hasattr(m, 'assigned_briefs') and m.assigned_briefs else "0",
        User.role: lambda m, a: m.role.value if m.role else "-",
        User.is_active: lambda m, a: "✅" if m.is_active else "❌",
        User.is_superuser: lambda m, a: "✅" if m.is_superuser else "❌",
    }
    column_labels = {
        User.is_active: "Active",
        User.is_superuser: "Admin",
        'tenant_users': "Tenants",
        'assigned_briefs_count': "Briefs",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True
    
    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(User.tenant_users).selectinload(TenantUser.tenant),
            selectinload(User.assigned_briefs)
        )


class TenantAdmin(ModelView, model=Tenant):
    """Admin interface for Tenant model.
    
    Displays tenant information including:
    - Basic tenant details (name, description)
    - Related users
    - Project count
    """
    column_list = [
        Tenant.id,
        Tenant.name,
        Tenant.domain,
        Tenant.description,
        'tenant_users',  # Changed from 'users' to 'tenant_users'
        'projects_count',
        'tracked_pages_count'
    ]
    column_searchable_list = [Tenant.name, Tenant.domain, Tenant.description]
    column_sortable_list = [
        Tenant.id,
        Tenant.name,
        Tenant.domain,
    ]
    column_formatters = {
        'tenant_users': lambda m, a: ", ".join([f"{tu.user.email} ({tu.user.role.value})" for tu in (m.tenant_users or [])]) or "-",
        'projects_count': lambda m, a: str(len(m.projects)) if hasattr(m, 'projects') and m.projects else "0",
        'tracked_pages_count': lambda m, a: str(len(m.tracked_pages)) if hasattr(m, 'tracked_pages') and m.tracked_pages else "0",
    }
    column_labels = {
        'tenant_users': "Users",
        'projects_count': "Projects",
        'tracked_pages_count': "Pages",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(Tenant.tenant_users).selectinload(TenantUser.user),
            selectinload(Tenant.projects),
            selectinload(Tenant.tracked_pages)
        )


class ProjectAdmin(ModelView, model=Project):
    """Admin interface for Project model.
    
    Displays project information including:
    - Basic project details (name, description)
    - Associated tenant
    - Count of tracked pages
    """
    column_list = [
        Project.id,
        Project.name,
        Project.description,
        'tenant',  # Show tenant name
        'tracked_pages',  # Show tracked pages count
        'briefs',  # Show briefs count
    ]
    column_searchable_list = [Project.name, Project.description]
    column_sortable_list = [
        Project.id,
        Project.name,
        Project.description,
    ]
    column_formatters = {
        'tenant': lambda m, a: m.tenant.name if m.tenant else "-",
        'tracked_pages': lambda m, a: str(len(m.tracked_pages)) if hasattr(m, 'tracked_pages') else "0",
        'briefs': lambda m, a: str(len(m.briefs)) if m.briefs else "0",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships.
        
        This prevents N+1 query issues when displaying tenant names and page counts.
        """
        query = super().list_query(request)
        return query.options(
            selectinload(Project.tenant),
            selectinload(Project.briefs)
        )


class TrackedPageAdmin(ModelView, model=TrackedPage):
    """Admin interface for TrackedPage model.
    
    Displays tracked page information including:
    - Page details (URL, title, language)
    - Page type and status
    - Associated tenant and brief
    - Counts of snapshots and metrics
    """
    column_list = [
        TrackedPage.id,
        TrackedPage.main_url,
        TrackedPage.title,
        TrackedPage.language,
        TrackedPage.page_type,
        TrackedPage.status,
        'tenant',  # Show tenant name
        'brief',  # Show brief title
        'snapshots',  # Show snapshots count
        'performance_metrics',  # Show metrics count
    ]
    column_searchable_list = [
        TrackedPage.main_url,
        TrackedPage.title,
        TrackedPage.language,
    ]
    column_sortable_list = [
        TrackedPage.id,
        TrackedPage.main_url,
        TrackedPage.title,
        TrackedPage.language,
        TrackedPage.page_type,
        TrackedPage.status,
    ]
    column_formatters = {
        'tenant': lambda m, a: m.tenant.name if m.tenant else "-",
        'brief': lambda m, a: m.brief.title if m.brief else "-",
        'snapshots': lambda m, a: str(len(m.snapshots)) if m.snapshots else "0",
        'performance_metrics': lambda m, a: str(len(m.performance_metrics)) if m.performance_metrics else "0",
        TrackedPage.language: lambda m, a: m.language.upper() if m.language else "-",
        TrackedPage.page_type: lambda m, a: m.page_type.title() if m.page_type else "-",
        TrackedPage.status: lambda m, a: f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>' if m.status else "-",
    }
    column_labels = {
        TrackedPage.main_url: "URL",
        TrackedPage.page_type: "Type",
        'performance_metrics': "Metrics",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships.
        
        This prevents N+1 query issues when displaying related data and counts.
        """
        query = super().list_query(request)
        return query.options(
            selectinload(TrackedPage.tenant),
            selectinload(TrackedPage.brief),
            selectinload(TrackedPage.snapshots),
            selectinload(TrackedPage.performance_metrics)
        )


class BriefAdmin(ModelView, model=Brief):
    """Admin interface for Brief model.
    
    Displays brief information including:
    - Basic brief details (title, status, priority)
    - Due date and focus keyword
    - Associated tracked pages and assigned user
    - Counts of sections and keywords
    """
    column_list = [
        Brief.id,
        Brief.title,
        Brief.status,
        Brief.priority,
        Brief.due_date,
        Brief.focus_keyword,
        'tracked_pages',  # Show tracked pages
        'assigned_to',  # Show assigned user
        'sections',  # Show sections count
        'keywords',  # Show keywords count
    ]
    column_searchable_list = [
        Brief.title,
        Brief.description,
        Brief.focus_keyword,
        Brief.status,
    ]
    column_sortable_list = [
        Brief.id,
        Brief.title,
        Brief.status,
        Brief.priority,
        Brief.due_date,
        Brief.focus_keyword,
    ]
    column_formatters = {
        'tracked_pages': lambda m, a: ", ".join([p.main_url for p in m.tracked_pages]) if m.tracked_pages else "-",
        'assigned_to': lambda m, a: m.assigned_to.email if m.assigned_to else "-",
        'sections': lambda m, a: str(len(m.sections)) if m.sections else "0",
        'keywords': lambda m, a: str(len(m.keywords)) if m.keywords else "0",
        Brief.status: lambda m, a: f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>' if m.status else "-",
        Brief.priority: lambda m, a: f'{"⭐" * (6 - m.priority)}' if m.priority else "❓",
    }
    column_labels = {
        Brief.focus_keyword: "Focus Keyword",
        'tracked_pages': "Pages",
        'assigned_to': "Owner",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships.
        
        This prevents N+1 query issues when displaying related data and counts.
        """
        query = super().list_query(request)
        return query.options(
            selectinload(Brief.tracked_pages),
            selectinload(Brief.assigned_to),
            selectinload(Brief.sections),
            selectinload(Brief.keywords)
        )


class BriefSectionAdmin(ModelView, model=BriefSection):
    """Admin interface for BriefSection model.
    
    Displays brief section information including:
    - Section details (name, content)
    - Display status
    - Associated brief
    """
    column_list = [
        BriefSection.id,
        BriefSection.name,
        BriefSection.content,
        BriefSection.display,
        'brief',  # Show brief title
    ]
    column_searchable_list = [
        BriefSection.name,
        BriefSection.content,
    ]
    column_sortable_list = [
        BriefSection.id,
        BriefSection.name,
        BriefSection.display,
    ]
    column_formatters = {
        'brief': lambda m, a: m.brief.title if m.brief else "-",
        BriefSection.content: lambda m, a: f"{m.content[:100]}..." if m.content else "-",  # Truncate long content
        BriefSection.display: lambda m, a: "✅" if m.display else "❌",  # Show checkmark or X
    }
    column_labels = {
        BriefSection.name: "Section Name",
        BriefSection.display: "Visible",
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships.
        
        This prevents N+1 query issues when displaying brief titles.
        """
        query = super().list_query(request)
        return query.options(
            selectinload(BriefSection.brief)
        )


def setup_admin(app: FastAPI) -> Admin:
    """Set up admin interface."""
    authentication_backend = AdminAuth(secret_key=settings.SECRET_KEY)
    admin = Admin(
        app=app,
        engine=engine,
        authentication_backend=authentication_backend,
        title=f"{settings.APP_NAME} Admin",
        base_url="/admin",  # This ensures admin is mounted at /admin
        templates_dir="templates",  # Optional: for custom templates
    )

    # Register ModelViews
    admin.add_view(UserAdmin)
    admin.add_view(TenantAdmin)
    admin.add_view(ProjectAdmin)
    admin.add_view(TrackedPageAdmin)
    admin.add_view(BriefAdmin)
    admin.add_view(BriefSectionAdmin)

    return admin 