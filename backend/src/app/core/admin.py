from typing import Optional
from datetime import datetime, UTC
from loguru import logger
import os

from fastapi import FastAPI, Request, Response, staticfiles
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy.orm import selectinload

from src.app.core.security import verify_token, TokenType, create_access_token
from src.app.models.user import User
from src.app.models.tenant import Tenant
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import Brief, BriefSection, SectionTemplate, Placement
from src.app.core.db.database import engine, async_session
from src.app.core.auth.password import get_password_hash
from src.app.crud.crud_users import crud_users
from src.app.core.config import settings
from markupsafe import Markup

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
    icon = "fa fa-users"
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
        'tenant_users',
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
    
    @staticmethod
    def format_tenant_users(model):
        if not hasattr(model, 'tenant_users') or not model.tenant_users:
            return "-"
        try:
            return [
                f"{tu.tenant.name}"
                for tu in model.tenant_users
                if hasattr(tu, 'tenant') and tu.tenant
            ] or "-"
        except Exception:
            return "Error loading tenants"
    
    @staticmethod
    def format_assigned_briefs(model):
        if not hasattr(model, 'assigned_briefs') or not model.assigned_briefs:
            return "0"
        try:
            return str(len(model.assigned_briefs))
        except Exception:
            return "Error loading briefs"
    
    column_formatters = {
        'tenant_users': lambda m, a: UserAdmin.format_tenant_users(m),
        'assigned_briefs_count': lambda m, a: UserAdmin.format_assigned_briefs(m),
        User.role: lambda m, a: m.role.value if m.role else "-",
        User.is_active: lambda m, a: "✅ Active" if m.is_active else "❌ Inactive",
        User.is_superuser: lambda m, a: "✅ Admin" if m.is_superuser else "❌ Regular User",
        User.is_deleted: lambda m, a: "Yes" if m.is_deleted else "No",
        User.deleted_at: lambda m, a: m.deleted_at.strftime("%Y-%m-%d %H:%M:%S") if m.deleted_at else "-",
        User.created_at: lambda m, a: m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-",
        User.updated_at: lambda m, a: m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-",
    }
    column_labels = {
        User.email: "Email",
        User.username: "Username",
        User.name: "Full Name",
        User.first_name: "First Name",
        User.last_name: "Last Name",
        User.is_active: "Active",
        User.is_superuser: "Admin",
        User.role: "Role",
        User.hashed_password: "Password",
        'tenant_users': "Tenants",
        'assigned_briefs_count': "Briefs",
    }
    form_edit_rules = [
        "email",
        "username",
        "name",
        "first_name",
        "last_name",
        "is_active",
        "is_superuser",
        "role",
        "tenant_users"
    ]
    form_excluded_columns = [
        'is_deleted',
        'deleted_at',
        'created_at',
        'updated_at',
        'assigned_briefs',
    ]

    form_widget_args = {
        'email': {
            'placeholder': 'user@example.com'
        },
        'username': {
            'placeholder': 'username'
        },
        'name': {
            'placeholder': 'Full Name'
        },
        'first_name': {
            'placeholder': 'First Name'
        },
        'last_name': {
            'placeholder': 'Last Name'
        },
        'hashed_password': {
            'type': 'password'
        }
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    async def on_model_change(self, data, model, is_created, request) -> None:
        if is_created:
            now = datetime.now(UTC)
            # Hash the password before saving into DB !
            data["hashed_password"]=get_password_hash(data["hashed_password"])
            data["created_at"]=now
            data["updated_at"]=now
        return None
    
    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(User.tenant_users).selectinload(TenantUser.tenant),
            selectinload(User.assigned_briefs),
            selectinload(User.tenant_users).selectinload(TenantUser.user)
        )

class TenantAdmin(ModelView, model=Tenant):
    icon = "fa fa-building"

    """Admin interface for Tenant model.
    
    Displays tenant information including:
    - Basic tenant details (name, description)
    - Related users
    - Tracked pages count
    """
    column_list = [
        Tenant.id,
        Tenant.name,
        Tenant.domain,
        Tenant.description,
        'tenant_users',
        'tracked_pages_count'
    ]
    column_searchable_list = [Tenant.name, Tenant.domain, Tenant.description]
    column_sortable_list = [
        Tenant.id,
        Tenant.name,
        Tenant.domain,
    ]
    
    form_excluded_columns = [
        'is_deleted',
        'tenant_users',
        'tracked_pages',
    ]
    
    form_widget_args = {
        'name': {
            'placeholder': 'Tenant Name'
        },
        'domain': {
            'placeholder': 'example.com'
        },
        'description': {
            'placeholder': 'Brief description of the tenant'
        }
    }
    
    @staticmethod
    def format_tenant_users(model):
        if not hasattr(model, 'tenant_users') or not model.tenant_users:
            return "-"
        try:
            return [
                f"{tu.user.email}"
                for tu in model.tenant_users
                if hasattr(tu, 'user') and tu.user
            ] or "-"
        except Exception:
            return "Error loading users"
    
    @staticmethod
    def format_tracked_pages_count(model):
        if not hasattr(model, 'tracked_pages'):
            return "0"
        try:
            return str(len(model.tracked_pages))
        except Exception:
            return "Error loading pages"
    
    column_formatters = {
        'tenant_users': lambda m, a: TenantAdmin.format_tenant_users(m),
        'tracked_pages_count': lambda m, a: TenantAdmin.format_tracked_pages_count(m),
        Tenant.is_deleted: lambda m, a: "Yes" if m.is_deleted else "No",
    }
    
    column_labels = {
        Tenant.name: "Name",
        Tenant.domain: "Domain",
        Tenant.description: "Description",
        'tenant_users': "Users",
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
            selectinload(Tenant.tracked_pages)
        )


class TrackedPageAdmin(ModelView, model=TrackedPage):
    icon = "fa fa-link"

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
        'tenant',
        'brief',
        'snapshots',
        'performance_metrics',
        'placements',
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
    
    form_excluded_columns = [
        'snapshots',
        'performance_metrics',
    ]
    
    form_widget_args = {
        'main_url': {
            'placeholder': 'https://example.com/page'
        },
        'title': {
            'placeholder': 'Page Title'
        }
    }
    
    column_formatters = {
        'tenant': lambda m, a: f"{m.tenant.name} ({m.tenant.domain})" if m.tenant else "-",
        'brief': lambda m, a: f"{m.brief.title} ({m.brief.status})" if m.brief else "-",
        'snapshots': lambda m, a: [
            f"{snapshot.scraped_at.strftime('%Y-%m-%d %H:%M:%S')}"
            for snapshot in (m.snapshots or [])
        ] if m.snapshots else "-",
        'performance_metrics': lambda m, a: [
            f"{metric.date.strftime('%Y-%m-%d')}"
            for metric in (m.performance_metrics or [])
        ] if m.performance_metrics else "-",
        'placements': lambda m, a: [
            f"{placement.keyword.keyword_text} (Position: {placement.position})"
            for placement in (m.placements or [])
        ] if m.placements else "-",
        TrackedPage.language: lambda m, a: m.language.value.upper() if m.language else "-",
        TrackedPage.page_type: lambda m, a: m.page_type.value.title() if m.page_type else "-",
        TrackedPage.status: lambda m, a: Markup(f'<span class="badge bg-{m.status.value.lower()}">{m.status.value.title()}</span>') if m.status else "-",
    }
    
    column_labels = {
        TrackedPage.main_url: "URL",
        TrackedPage.title: "Title",
        TrackedPage.language: "Language",
        TrackedPage.page_type: "Type",
        TrackedPage.status: "Status",
        'tenant': "Tenant",
        'brief': "Brief",
        'snapshots': "Snapshots",
        'performance_metrics': "Metrics",
        'placements': "Placements",
    }
    
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(TrackedPage.tenant),
            selectinload(TrackedPage.brief),
            selectinload(TrackedPage.snapshots),
            selectinload(TrackedPage.performance_metrics),
            selectinload(TrackedPage.placements).selectinload(Placement.keyword)
        )


class BriefAdmin(ModelView, model=Brief):
    icon = "fa fa-file-lines"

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
        'tracked_pages',
        'assigned_to',
        'sections',
        'keywords',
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
    ]
    
    form_excluded_columns = [
        'sections',
        'keywords',
        'created_at',
        'updated_at',
    ]
    
    form_widget_args = {
        'title': {
            'placeholder': 'Brief Title'
        },
        'description': {
            'placeholder': 'Brief description'
        },
        'focus_keyword': {
            'placeholder': 'Main keyword to focus on'
        }
    }
    
    column_formatters = {
        'tracked_pages': lambda m, a: [
            f"{page.main_url} {page.status.value}"
            for page in (m.tracked_pages or [])
        ] if m.tracked_pages else "-",
        'assigned_to': lambda m, a: f"{m.assigned_to.email} ({m.assigned_to.role.value})" if m.assigned_to else "-",
        'sections': lambda m, a: [
            f"{section.name} {'✅' if section.display else '❌'}"
            for section in (m.sections or [])
        ] if m.sections else "-",
        'keywords': lambda m, a: [
            f"{keyword.keyword.keyword_text}"
            for keyword in (m.keywords or [])
        ] if m.keywords else "-",
        Brief.status: lambda m, a: Markup(f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>') if m.status else "-",
        Brief.priority: lambda m, a: f'{"⭐" * (6 - m.priority)}' if m.priority else "❓",
        Brief.created_at: lambda m, a: m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-",
        Brief.updated_at: lambda m, a: m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-",
        Brief.due_date: lambda m, a: m.due_date.strftime("%Y-%m-%d") if m.due_date else "-",
    }
    
    column_labels = {
        Brief.title: "Title",
        Brief.description: "Description",
        Brief.status: "Status",
        Brief.priority: "Priority",
        Brief.due_date: "Due Date",
        Brief.focus_keyword: "Focus Keyword",
        'tracked_pages': "Pages",
        'assigned_to': "Owner",
        'sections': "Sections",
        'keywords': "Keywords",
    }
    
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(Brief.tracked_pages),
            selectinload(Brief.assigned_to),
            selectinload(Brief.sections),
            selectinload(Brief.keywords).selectinload(Brief.keywords.property.mapper.class_.keyword)
        )


class BriefSectionAdmin(ModelView, model=BriefSection):
    icon = "fa fa-align-left"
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
        'brief',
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
    
    form_excluded_columns = [
        'created_at',
        'updated_at',
    ]
    
    form_widget_args = {
        'name': {
            'placeholder': 'Section Name'
        },
        'content': {
            'placeholder': 'Section content'
        }
    }
    
    column_formatters = {
        'brief': lambda m, a: f"{m.brief.title} ({m.brief.status})" if m.brief else "-",
        BriefSection.content: lambda m, a: Markup(f"{m.content[:100]}...") if m.content else "-",
        BriefSection.display: lambda m, a: "✅ Visible" if m.display else "❌ Hidden",
        BriefSection.created_at: lambda m, a: m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-",
        BriefSection.updated_at: lambda m, a: m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-",
    }
    
    column_labels = {
        BriefSection.name: "Section Name",
        BriefSection.content: "Content",
        BriefSection.display: "Visible",
        'brief': "Brief",
    }
    
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(BriefSection.brief)
        )


class SectionTemplateAdmin(ModelView, model=SectionTemplate):
    icon = "fa fa-file"
    """Admin interface for SectionTemplate model.
    
    Displays section template information including:
    - Template details (type, language)
    - Default text content
    - Usage statistics
    """
    column_list = [
        SectionTemplate.id,
        SectionTemplate.section_type,
        SectionTemplate.language,
        SectionTemplate.default_text,
        SectionTemplate.created_at,
        SectionTemplate.updated_at,
        'sections_count'
    ]
    column_searchable_list = [
        SectionTemplate.section_type,
        SectionTemplate.default_text
    ]
    column_sortable_list = [
        SectionTemplate.id,
        SectionTemplate.section_type,
        SectionTemplate.language,
        SectionTemplate.created_at,
        SectionTemplate.updated_at
    ]
    
    form_excluded_columns = [
        'sections',
        'created_at',
        'updated_at',
        'is_deleted'
    ]
    
    form_widget_args = {
        'section_type': {
            'placeholder': 'e.g., overview, performance, keyword_analysis'
        },
        'default_text': {
            'placeholder': 'Template content with optional placeholders like {keyword}'
        }
    }
    
    @staticmethod
    def format_sections_count(model):
        """Format the count of sections using this template."""
        if not hasattr(model, 'sections'):
            return "0"
        try:
            return str(len(model.sections))
        except Exception:
            return "Error loading sections"
    
    column_formatters = {
        'sections_count': lambda m, a: SectionTemplateAdmin.format_sections_count(m),
        SectionTemplate.language: lambda m, a: m.language.value.upper() if m.language else "-",
        SectionTemplate.default_text: lambda m, a: Markup(f"{m.default_text[:100]}...") if m.default_text else "-",
        SectionTemplate.created_at: lambda m, a: m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-",
        SectionTemplate.updated_at: lambda m, a: m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-",
    }
    
    column_labels = {
        SectionTemplate.section_type: "Type",
        SectionTemplate.language: "Language",
        SectionTemplate.default_text: "Template Content",
        SectionTemplate.created_at: "Created",
        SectionTemplate.updated_at: "Updated",
        'sections_count': "Usage Count"
    }
    
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request):
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(SectionTemplate.sections)
        )



def setup_admin(app: FastAPI) -> Admin:
    """Set up admin interface."""
    # Set up static files directory for favicon and other static assets
    static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static")
    app.mount("/static", staticfiles.StaticFiles(directory=static_dir), name="static")
    
    # Add a route for favicon.ico
    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        favicon_path = os.path.join(static_dir, "favicon.ico")
        if os.path.exists(favicon_path):
            with open(favicon_path, "rb") as f:
                favicon_content = f.read()
            return Response(content=favicon_content, media_type="image/x-icon")
        return Response(status_code=404)
    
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
    admin.add_view(TrackedPageAdmin)
    admin.add_view(BriefAdmin)
    admin.add_view(BriefSectionAdmin)
    admin.add_view(SectionTemplateAdmin)

    return admin 