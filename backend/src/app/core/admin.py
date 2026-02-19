import os
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, ClassVar, cast

from fastapi import FastAPI, Request
from fastapi.responses import Response
from loguru import logger
from markupsafe import Markup
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy import select
from sqlalchemy.orm import (
    DeclarativeBase,
    selectinload,
)
from sqlalchemy.orm.attributes import InstrumentedAttribute
from sqlalchemy.sql import Select
from wtforms import SelectField, SelectMultipleField

from src.app.core.auth.password import get_password_hash
from src.app.core.config import settings
from src.app.core.db.database import async_session, engine
from src.app.core.security import TokenType, create_access_token, verify_token
from src.app.crud.crud_users import crud_users
from src.app.models.seo import (
    Brief,
    BriefSection,
    ContentOptimization,
    Document,
    DocumentRelation,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    SectionTemplate,
)
from src.app.models.tenant import Tenant, TenantSpendingEvent
from src.app.models.tenant_user import TenantUser
from src.app.models.tracked_page import TrackedPage
from src.app.models.enums import TenantRole
from src.app.models.user import User

# What sqladmin passes as the 2nd arg is fine to keep broad:
ModelProp = Any

# What your formatters actually return in your code:
Renderable = str | Sequence[str] | Markup  # add other variants if you use them

ColumnKey = str | InstrumentedAttribute[Any]
type Formatter[T] = Callable[[T, ModelProp], Renderable]
type TypedFormatters[T] = dict[ColumnKey, Formatter[T]]


_DOC_TYPE_TO_ADMIN_IDENTITY: dict[str, str] = {
    "brief": "brief",
    "content_optimization": "content-optimization",
}


def _format_related_docs(model: Any) -> Markup | str:
    """Format outgoing document relations as clickable links to admin detail pages."""
    rels = getattr(model, "outgoing_relations", None)
    if not rels:
        return "-"
    active = [r for r in rels if not r.is_deleted and r.target_document]
    if not active:
        return "-"
    items: list[str] = []
    for r in active[:5]:
        doc = r.target_document
        title = doc.title or "(untitled)"
        rel_type = r.relation_type.value
        doc_type = doc.type.value if doc.type else None
        identity = _DOC_TYPE_TO_ADMIN_IDENTITY.get(doc_type, "document") if doc_type else "document"
        items.append(
            f'<a href="/admin/{identity}/details/{doc.id}">{title}</a>'
            f" ({rel_type})"
        )
    if len(active) > 5:
        items.append(f"... +{len(active) - 5} more")
    return Markup(", ".join(items))


class TypedModelView[T: DeclarativeBase](ModelView):
    """A typed facade over sqladmin.ModelView for nicer formatter/labeller inference.

    Subclasses fill the *typed* dicts; this mixin copies them to the names
    that sqladmin expects (`column_formatters`, `column_labels`, etc.).
    """

    # ---- typed versions that you will fill in subclasses ----
    column_formatters_typed: ClassVar[TypedFormatters[T]] = {}
    column_formatters_detail_typed: ClassVar[TypedFormatters[T]] = {}
    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {}

    # ---- untyped names that sqladmin actually reads ----
    column_formatters: ClassVar[dict[Any, Callable[..., Any]]]
    column_formatters_detail: ClassVar[dict[Any, Callable[..., Any]]]
    column_labels: ClassVar[dict[Any, str]]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)

        # Make sqladmin see the dicts, while preserving your type safety.
        cls.column_formatters = cast(
            dict[Any, Callable[..., Any]],
            dict(cls.column_formatters_typed),
        )
        cls.column_formatters_detail = cast(
            dict[Any, Callable[..., Any]],
            dict(cls.column_formatters_detail_typed),
        )
        cls.column_labels = dict(cls.column_labels_typed)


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
            username, password = cast(str, form["username"]), cast(
                str, form["password"]
            )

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

    async def authenticate(self, request: Request) -> bool:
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
class UserAdmin(TypedModelView[User], model=User):
    """Admin interface for User model.

    Displays user information including:
    - Basic user details (email, username, name)
    - Status flags (active, superuser)
    - Role information
    - Related tenants
    - Count of assigned briefs
    """

    icon = "fa fa-users"
    column_list = [
        User.id,
        User.email,
        User.username,
        User.name,
        User.is_active,
        User.is_superuser,
        User.role,
        "tenant_users",
        "assigned_briefs_count",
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
    def format_tenant_users(model: User) -> list[str] | str:
        if not hasattr(model, "tenant_users") or not model.tenant_users:
            return "-"
        try:
            return [f"{tu.tenant.name}" for tu in model.tenant_users if hasattr(tu, "tenant") and tu.tenant] or "-"
        except Exception:
            return "Error loading tenants"

    @staticmethod
    def format_assigned_briefs(model: User) -> str:
        if not hasattr(model, "assigned_briefs") or not model.assigned_briefs:
            return "0"
        try:
            return str(len(model.assigned_briefs))
        except Exception:
            return "Error loading briefs"

    column_formatters_typed: ClassVar[TypedFormatters[User]] = {
        "tenant_users": lambda m, a: UserAdmin.format_tenant_users(m),
        "assigned_briefs_count": lambda m, a: UserAdmin.format_assigned_briefs(m),
        User.role: lambda m, a: m.role.value if m.role else "-",
        User.is_active: lambda m, a: "✅ Active" if m.is_active else "❌ Inactive",
        User.is_superuser: lambda m, a: (
            "✅ Admin" if m.is_superuser else "❌ Regular User"
        ),
        User.is_deleted: lambda m, a: "Yes" if m.is_deleted else "No",
        User.deleted_at: lambda m, a: (
            m.deleted_at.strftime("%Y-%m-%d %H:%M:%S") if m.deleted_at else "-"
        ),
        User.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        User.updated_at: lambda m, a: (
            m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-"
        ),
    }
    column_labels_typed = {
        User.email: "Email",
        User.username: "Username",
        User.name: "Full Name",
        User.first_name: "First Name",
        User.last_name: "Last Name",
        User.is_active: "Active",
        User.is_superuser: "Admin",
        User.role: "Role",
        User.hashed_password: "Password",
        "tenant_users": "Tenants",
        "assigned_briefs_count": "Briefs",
    }
    form_create_rules = [
        "email",
        "username",
        "name",
        "first_name",
        "last_name",
        "hashed_password",
        "is_active",
        "is_superuser",
        "role",
        "tenant_select",
        "tenant_role_select",
    ]
    form_edit_rules = [
        "email",
        "username",
        "name",
        "first_name",
        "last_name",
        "hashed_password",
        "is_active",
        "is_superuser",
        "role",
        "tenant_users",
    ]
    form_excluded_columns = [
        "is_deleted",
        "deleted_at",
        "created_at",
        "updated_at",
        "assigned_briefs",
        "spending_events",
        "oauth_sub",
    ]

    form_widget_args = {
        "email": {"placeholder": "user@example.com"},
        "username": {"placeholder": "username"},
        "name": {"placeholder": "Full Name"},
        "first_name": {"placeholder": "First Name"},
        "last_name": {"placeholder": "Last Name"},
        "hashed_password": {"type": "password"},
    }
    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    async def scaffold_form(self, rules: list[str] | None = None) -> type:
        form_class = await super().scaffold_form(rules)
        # Inject tenant assignment fields only for the create form
        if rules and "tenant_select" in rules:
            async with async_session() as session:
                result = await session.execute(
                    select(Tenant.id, Tenant.name).where(Tenant.is_deleted == False)  # noqa: E712
                )
                tenant_choices = [(row.id, row.name) for row in result.all()]
            form_class.tenant_select = SelectMultipleField(
                "Assign to Tenants", coerce=int, choices=tenant_choices
            )
            form_class.tenant_role_select = SelectField(
                "Tenant Role",
                coerce=str,
                choices=[(r.value, r.value.title()) for r in TenantRole],
                default=TenantRole.MEMBER.value,
            )
        return form_class

    async def on_model_change(self, data: dict, model: Any, is_created: bool, request: Request) -> None:
        # Pop custom fields before sqladmin tries to set them on the model
        tenant_ids = data.pop("tenant_select", [])
        tenant_role = data.pop("tenant_role_select", TenantRole.MEMBER.value)
        if is_created:
            request.state._pending_tenant_ids = tenant_ids
            request.state._pending_tenant_role = tenant_role
            now = datetime.now(UTC)
            data["hashed_password"] = get_password_hash(data["hashed_password"])
            data["created_at"] = now
            data["updated_at"] = now
        else:
            # Re-hash only if the password was actually changed
            if data.get("hashed_password") and data["hashed_password"] != model.hashed_password:
                data["hashed_password"] = get_password_hash(data["hashed_password"])
        return None

    async def after_model_change(self, data: dict, model: Any, is_created: bool, request: Request) -> None:
        if is_created:
            tenant_ids: list[int] = getattr(request.state, "_pending_tenant_ids", [])
            tenant_role: str = getattr(request.state, "_pending_tenant_role", TenantRole.MEMBER.value)
            if tenant_ids:
                async with async_session() as session:
                    now = datetime.now(UTC)
                    for tid in tenant_ids:
                        tu = TenantUser(
                            user_id=model.id,
                            tenant_id=int(tid),
                            role=tenant_role,
                            created_at=now,
                            updated_at=now,
                        )
                        session.add(tu)
                    await session.commit()

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(User.tenant_users).selectinload(TenantUser.tenant),
            selectinload(User.assigned_briefs),
            selectinload(User.tenant_users).selectinload(TenantUser.user),
        )


class TenantAdmin(TypedModelView[Tenant], model=Tenant):
    """Admin interface for Tenant model.

    Displays tenant information including:
    - Basic tenant details (name, description)
    - Related users
    - Tracked pages count
    """

    icon = "fa fa-building"
    column_list = [Tenant.id, Tenant.name, Tenant.domain, Tenant.description, "tenant_users", "tracked_pages_count"]
    column_searchable_list = [Tenant.name, Tenant.domain, Tenant.description]
    column_sortable_list = [
        Tenant.id,
        Tenant.name,
        Tenant.domain,
    ]

    form_excluded_columns = [
        "is_deleted",
        "tenant_users",
        "tracked_pages",
    ]

    form_widget_args = {
        "name": {"placeholder": "Tenant Name"},
        "domain": {"placeholder": "example.com"},
        "description": {"placeholder": "Brief description of the tenant"},
    }

    @staticmethod
    def format_tenant_users(model: Tenant) -> list[str] | str:
        if not hasattr(model, "tenant_users") or not model.tenant_users:
            return "-"
        try:
            return [f"{tu.user.email}" for tu in model.tenant_users if hasattr(tu, "user") and tu.user] or "-"
        except Exception:
            return "Error loading users"

    @staticmethod
    def format_tracked_pages_count(model: Tenant) -> str:
        if not hasattr(model, "tracked_pages"):
            return "0"
        try:
            return str(len(model.tracked_pages))
        except Exception:
            return "Error loading pages"

    column_formatters_typed: ClassVar[TypedFormatters[Tenant]] = {
        "tenant_users": lambda m, a: TenantAdmin.format_tenant_users(m),
        "tracked_pages_count": lambda m, a: TenantAdmin.format_tracked_pages_count(m),
        Tenant.is_deleted: lambda m, a: "Yes" if m.is_deleted else "No",
    }

    column_labels_typed = {
        Tenant.name: "Name",
        Tenant.domain: "Domain",
        Tenant.description: "Description",
        "tenant_users": "Users",
        "tracked_pages_count": "Pages",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(Tenant.tenant_users).selectinload(TenantUser.user), selectinload(Tenant.tracked_pages)
        )


class TrackedPageAdmin(TypedModelView[TrackedPage], model=TrackedPage):
    """Admin interface for TrackedPage model.

    Displays tracked page information including:
    - Page details (URL, title, language)
    - Page type and status
    - Associated tenant and brief
    - Counts of snapshots and metrics
    """

    icon = "fa fa-link"
    column_list = [
        TrackedPage.id,
        TrackedPage.main_url,
        TrackedPage.title,
        TrackedPage.language,
        TrackedPage.page_type,
        TrackedPage.status,
        "tenant",
        "brief",
        "snapshots",
        "performance_metrics",
        "placements",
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
        "snapshots",
        "performance_metrics",
    ]

    form_widget_args = {"main_url": {"placeholder": "https://example.com/page"}, "title": {"placeholder": "Page Title"}}

    column_formatters_typed: ClassVar[TypedFormatters[TrackedPage]] = {
        "tenant": lambda m, a: (
            f"{m.tenant.name} ({m.tenant.domain})" if m.tenant else "-"
        ),
        "brief": lambda m, a: f"{m.brief.title} ({m.brief.status})" if m.brief else "-",
        "snapshots": lambda m, a: (
            f"{len(m.snapshots)} snapshot{'s' if len(m.snapshots) != 1 else ''}"
            if m.snapshots
            else "-"
        ),
        "performance_metrics": lambda m, a: (
            f"{len(m.performance_metrics)} metric{'s' if len(m.performance_metrics) != 1 else ''}"
            if m.performance_metrics
            else "-"
        ),
        "placements": lambda m, a: (
            (
                [f"{p.keyword.keyword_text} (#{p.position})" for p in m.placements[:5]]
                + ([f"... +{len(m.placements) - 5} more"] if len(m.placements) > 5 else [])
            )
            if m.placements
            else "-"
        ),
        TrackedPage.language: lambda m, a: (
            m.language.value.upper() if m.language else "-"
        ),
        TrackedPage.page_type: lambda m, a: (
            m.page_type.value.title() if m.page_type else "-"
        ),
        TrackedPage.status: lambda m, a: (
            Markup(
                f'<span class="badge bg-{m.status.value.lower()}">{m.status.value.title()}</span>'
            )
            if m.status
            else "-"
        ),
    }

    column_labels_typed = {
        TrackedPage.main_url: "URL",
        TrackedPage.title: "Title",
        TrackedPage.language: "Language",
        TrackedPage.page_type: "Type",
        TrackedPage.status: "Status",
        "tenant": "Tenant",
        "brief": "Brief",
        "snapshots": "Snapshots",
        "performance_metrics": "Metrics",
        "placements": "Placements",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(TrackedPage.tenant),
            selectinload(TrackedPage.document),
            selectinload(TrackedPage.snapshots),
            selectinload(TrackedPage.performance_metrics),
            selectinload(TrackedPage.placements).selectinload(Placement.keyword),
        )


class BriefAdmin(TypedModelView[Brief], model=Brief):
    """Admin interface for Brief model.

    Displays brief information including:
    - Basic brief details (title, status, priority)
    - Due date and focus keyword
    - Associated tracked pages and assigned user
    - Counts of sections and keywords
    """

    icon = "fa fa-file-lines"
    column_list = [
        Brief.id,
        Brief.title,
        Brief.status,
        Brief.priority,
        Brief.due_date,
        Brief.focus_keyword,
        "tracked_pages",
        "assigned_to",
        "sections",
        "keywords",
        "related_documents",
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
        "sections",
        "keywords",
        "created_at",
        "updated_at",
    ]

    form_widget_args = {
        "title": {"placeholder": "Brief Title"},
        "description": {"placeholder": "Brief description"},
        "focus_keyword": {"placeholder": "Main keyword to focus on"},
    }

    column_formatters_typed: ClassVar[TypedFormatters[Brief]] = {
        "tracked_pages": lambda m, a: (
            [f"{page.main_url} {page.status.value}" for page in (m.tracked_pages or [])]
            if m.tracked_pages
            else "-"
        ),
        "assigned_to": lambda m, a: (
            f"{m.assigned_to.email} ({m.assigned_to.role.value})"
            if m.assigned_to
            else "-"
        ),
        "sections": lambda m, a: (
            [
                f"{section.name} {'✅' if section.display else '❌'}"
                for section in (m.sections or [])
            ]
            if m.sections
            else "-"
        ),
        "keywords": lambda m, a: (
            (
                [f"{kw.keyword.keyword_text}" for kw in m.keywords[:5]]
                + ([f"... +{len(m.keywords) - 5} more"] if len(m.keywords) > 5 else [])
            )
            if m.keywords
            else "-"
        ),
        Brief.status: lambda m, a: (
            Markup(
                f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>'
            )
            if m.status
            else "-"
        ),
        Brief.priority: lambda m, a: (
            f"{'⭐' * (6 - m.priority)}" if m.priority else "❓"
        ),
        Brief.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        Brief.updated_at: lambda m, a: (
            m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-"
        ),
        Brief.due_date: lambda m, a: (
            m.due_date.strftime("%Y-%m-%d") if m.due_date else "-"
        ),
        "related_documents": lambda m, a: _format_related_docs(m),
    }

    column_labels_typed = {
        Brief.title: "Title",
        Brief.description: "Description",
        Brief.status: "Status",
        Brief.priority: "Priority",
        Brief.due_date: "Due Date",
        Brief.focus_keyword: "Focus Keyword",
        "tracked_pages": "Pages",
        "assigned_to": "Owner",
        "sections": "Sections",
        "keywords": "Keywords",
        "related_documents": "Related Docs",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(Brief.tracked_pages),
            selectinload(Brief.assigned_to),
            selectinload(Brief.sections),
            selectinload(Brief.keywords).selectinload(Brief.keywords.property.mapper.class_.keyword),
            selectinload(Document.outgoing_relations).selectinload(DocumentRelation.target_document),
        )


class BriefSectionAdmin(TypedModelView[BriefSection], model=BriefSection):
    """Admin interface for BriefSection model.

    Displays brief section information including:
    - Section details (name, content)
    - Display status
    - Associated brief
    """

    icon = "fa fa-align-left"
    column_list = [
        BriefSection.id,
        BriefSection.name,
        BriefSection.content,
        BriefSection.display,
        "brief",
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
        "created_at",
        "updated_at",
    ]

    form_widget_args = {"name": {"placeholder": "Section Name"}, "content": {"placeholder": "Section content"}}

    column_formatters_typed: ClassVar[TypedFormatters[BriefSection]] = {
        "brief": lambda m, a: f"{m.brief.title} ({m.brief.status})" if m.brief else "-",
        BriefSection.content: lambda m, a: (
            Markup(f"{m.content[:100]}...") if m.content else "-"
        ),
        BriefSection.display: lambda m, a: "✅ Visible" if m.display else "❌ Hidden",
        BriefSection.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        BriefSection.updated_at: lambda m, a: (
            m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-"
        ),
    }

    column_labels_typed = {
        BriefSection.name: "Section Name",
        BriefSection.content: "Content",
        BriefSection.display: "Visible",
        "brief": "Brief",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(selectinload(BriefSection.document))


class SectionTemplateAdmin(TypedModelView[SectionTemplate], model=SectionTemplate):
    """Admin interface for SectionTemplate model.

    Displays section template information including:
    - Template details (type, language)
    - Default text content
    - Usage statistics
    """

    icon = "fa fa-file"
    column_list = [
        SectionTemplate.id,
        SectionTemplate.section_type,
        SectionTemplate.language,
        SectionTemplate.default_text,
        SectionTemplate.created_at,
        SectionTemplate.updated_at,
        "sections_count",
    ]
    column_searchable_list = [SectionTemplate.section_type, SectionTemplate.default_text]
    column_sortable_list = [
        SectionTemplate.id,
        SectionTemplate.section_type,
        SectionTemplate.language,
        SectionTemplate.created_at,
        SectionTemplate.updated_at,
    ]

    form_excluded_columns = ["sections", "created_at", "updated_at", "is_deleted"]

    form_widget_args = {
        "section_type": {"placeholder": "e.g., overview, performance, keyword_analysis"},
        "default_text": {"placeholder": "Template content with optional placeholders like {keyword}"},
    }

    @staticmethod
    def format_sections_count(model: SectionTemplate) -> str:
        """Format the count of sections using this template."""
        if not hasattr(model, "sections"):
            return "0"
        try:
            return str(len(model.sections))
        except Exception:
            return "Error loading sections"

    column_formatters_typed: ClassVar[TypedFormatters[SectionTemplate]] = {
        "sections_count": lambda m, a: SectionTemplateAdmin.format_sections_count(m),
        SectionTemplate.language: lambda m, a: (
            m.language.value.upper() if m.language else "-"
        ),
        SectionTemplate.default_text: lambda m, a: (
            Markup(f"{m.default_text[:100]}...") if m.default_text else "-"
        ),
        SectionTemplate.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        SectionTemplate.updated_at: lambda m, a: (
            m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-"
        ),
    }

    column_labels_typed = {
        SectionTemplate.section_type: "Type",
        SectionTemplate.language: "Language",
        SectionTemplate.default_text: "Template Content",
        SectionTemplate.created_at: "Created",
        SectionTemplate.updated_at: "Updated",
        "sections_count": "Usage Count",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(selectinload(SectionTemplate.sections))


class TenantUserAdmin(TypedModelView[TenantUser], model=TenantUser):
    """Admin interface for TenantUser model.

    Manages user-tenant associations with role assignment. This is the proper way to assign users to tenants.
    """

    icon = "fa fa-user-plus"
    name = "Tenant User"
    name_plural = "Tenant Users"
    column_list = [
        TenantUser.id,
        "user",
        "tenant",
        TenantUser.role,
        TenantUser.created_at,
    ]
    column_searchable_list = [TenantUser.role]
    column_sortable_list = [
        TenantUser.id,
        TenantUser.role,
        TenantUser.created_at,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "is_deleted",
        "created_at",
        "updated_at",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[TenantUser]] = {
        "user": lambda m, a: f"{m.user.email}" if m.user else "-",
        "tenant": lambda m, a: f"{m.tenant.name}" if m.tenant else "-",
        TenantUser.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "user": "User",
        "tenant": "Tenant",
        TenantUser.role: "Role",
        TenantUser.created_at: "Created",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(TenantUser.user),
            selectinload(TenantUser.tenant),
        )


class TenantSpendingEventAdmin(TypedModelView[TenantSpendingEvent], model=TenantSpendingEvent):
    """Admin interface for TenantSpendingEvent model.

    Read-only view of the append-only spending ledger.
    """

    icon = "fa fa-coins"
    name = "Spending Event"
    name_plural = "Spending Events"
    column_list = [
        TenantSpendingEvent.id,
        "tenant",
        "user",
        TenantSpendingEvent.operation,
        TenantSpendingEvent.amount,
        "document",
        TenantSpendingEvent.created_at,
    ]
    column_searchable_list = [TenantSpendingEvent.operation]
    column_sortable_list = [
        TenantSpendingEvent.id,
        TenantSpendingEvent.operation,
        TenantSpendingEvent.amount,
        TenantSpendingEvent.created_at,
    ]
    column_default_sort = ("id", True)

    column_formatters_typed: ClassVar[TypedFormatters[TenantSpendingEvent]] = {
        "tenant": lambda m, a: f"{m.tenant.name}" if m.tenant else "-",
        "user": lambda m, a: f"{m.user.email}" if m.user else "-",
        "document": lambda m, a: f"{m.document.title} ({m.document.type})" if m.document else "-",
        TenantSpendingEvent.operation: lambda m, a: (
            m.operation.replace("_", " ").title() if m.operation else "-"
        ),
        TenantSpendingEvent.amount: lambda m, a: f"{m.amount:.4f}" if m.amount is not None else "-",
        TenantSpendingEvent.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "tenant": "Tenant",
        "user": "User",
        "document": "Document",
        TenantSpendingEvent.operation: "Operation",
        TenantSpendingEvent.amount: "Amount",
        TenantSpendingEvent.created_at: "Date",
    }

    # Append-only ledger: read-only in admin
    can_create = False
    can_edit = False
    can_delete = False
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        """Override list_query to eagerly load relationships."""
        query = super().list_query(request)
        return query.options(
            selectinload(TenantSpendingEvent.tenant),
            selectinload(TenantSpendingEvent.user),
            selectinload(TenantSpendingEvent.document),
        )


class PageSnapshotAdmin(TypedModelView[PageSnapshot], model=PageSnapshot):
    """Admin interface for PageSnapshot model."""

    icon = "fa fa-camera"
    name = "Page Snapshot"
    name_plural = "Page Snapshots"
    column_list = [
        PageSnapshot.id,
        "tracked_page",
        PageSnapshot.url,
        PageSnapshot.title,
        PageSnapshot.status,
        PageSnapshot.scraped_at,
        PageSnapshot.analyzed_at,
    ]
    column_searchable_list = [PageSnapshot.url, PageSnapshot.title, PageSnapshot.status]
    column_sortable_list = [
        PageSnapshot.id,
        PageSnapshot.status,
        PageSnapshot.scraped_at,
        PageSnapshot.analyzed_at,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "content",
        "raw_html",
        "cleaned_html",
        "markdown_content",
        "content_analysis",
        "page_metadata",
        "content_hash",
        "headings",
        "page_content",
        "content_optimizations",
        "is_deleted",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[PageSnapshot]] = {
        "tracked_page": lambda m, a: f"{m.tracked_page.main_url}" if m.tracked_page else "-",
        PageSnapshot.scraped_at: lambda m, a: (
            m.scraped_at.strftime("%Y-%m-%d %H:%M:%S") if m.scraped_at else "-"
        ),
        PageSnapshot.analyzed_at: lambda m, a: (
            m.analyzed_at.strftime("%Y-%m-%d %H:%M:%S") if m.analyzed_at else "-"
        ),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "tracked_page": "Page",
        PageSnapshot.url: "URL",
        PageSnapshot.title: "Title",
        PageSnapshot.status: "Status",
        PageSnapshot.scraped_at: "Scraped",
        PageSnapshot.analyzed_at: "Analyzed",
    }

    can_create = False
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(selectinload(PageSnapshot.tracked_page))


class PerformanceMetricsAdmin(TypedModelView[PerformanceMetrics], model=PerformanceMetrics):
    """Admin interface for PerformanceMetrics model."""

    icon = "fa fa-chart-line"
    name = "Performance Metric"
    name_plural = "Performance Metrics"
    column_list = [
        PerformanceMetrics.id,
        "tracked_page",
        PerformanceMetrics.date,
        PerformanceMetrics.impressions,
        PerformanceMetrics.clicks,
        PerformanceMetrics.ctr,
        PerformanceMetrics.position,
        PerformanceMetrics.source,
    ]
    column_searchable_list = [PerformanceMetrics.source]
    column_sortable_list = [
        PerformanceMetrics.id,
        PerformanceMetrics.date,
        PerformanceMetrics.impressions,
        PerformanceMetrics.clicks,
        PerformanceMetrics.ctr,
        PerformanceMetrics.position,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "metrics",
        "ai_insights",
        "is_deleted",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[PerformanceMetrics]] = {
        "tracked_page": lambda m, a: f"{m.tracked_page.main_url}" if m.tracked_page else "-",
        PerformanceMetrics.date: lambda m, a: (
            m.date.strftime("%Y-%m-%d") if m.date else "-"
        ),
        PerformanceMetrics.ctr: lambda m, a: f"{m.ctr:.2%}" if m.ctr is not None else "-",
        PerformanceMetrics.position: lambda m, a: f"{m.position:.1f}" if m.position is not None else "-",
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "tracked_page": "Page",
        PerformanceMetrics.date: "Date",
        PerformanceMetrics.impressions: "Impressions",
        PerformanceMetrics.clicks: "Clicks",
        PerformanceMetrics.ctr: "CTR",
        PerformanceMetrics.position: "Avg Position",
        PerformanceMetrics.source: "Source",
    }

    can_create = False
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(selectinload(PerformanceMetrics.tracked_page))


class PlacementAdmin(TypedModelView[Placement], model=Placement):
    """Admin interface for Placement model."""

    icon = "fa fa-map-pin"
    name = "Placement"
    name_plural = "Placements"
    column_list = [
        Placement.id,
        "tracked_page",
        "keyword",
        Placement.position,
        Placement.date,
        Placement.manual,
    ]
    column_sortable_list = [
        Placement.id,
        Placement.position,
        Placement.date,
        Placement.manual,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "is_deleted",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[Placement]] = {
        "tracked_page": lambda m, a: f"{m.tracked_page.main_url}" if m.tracked_page else "-",
        "keyword": lambda m, a: f"{m.keyword.keyword_text}" if m.keyword else "-",
        Placement.date: lambda m, a: m.date.strftime("%Y-%m-%d") if m.date else "-",
        Placement.manual: lambda m, a: "Manual" if m.manual else "Auto",
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "tracked_page": "Page",
        "keyword": "Keyword",
        Placement.position: "Position",
        Placement.date: "Date",
        Placement.manual: "Type",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(
            selectinload(Placement.tracked_page),
            selectinload(Placement.keyword),
        )


class ContentOptimizationAdmin(TypedModelView[ContentOptimization], model=ContentOptimization):
    """Admin interface for ContentOptimization model.

    Uses string keys for inherited Document columns to avoid 'property' vs InstrumentedAttribute issues with joined-
    table inheritance.
    """

    icon = "fa fa-wand-magic-sparkles"
    name = "Content Optimization"
    name_plural = "Content Optimizations"
    column_list = [
        "id",
        "title",
        "status",
        "focus_keyword",
        "tenant",
        "page_snapshot",
        ContentOptimization.meta_title,
        "related_documents",
        "created_at",
        "updated_at",
    ]
    column_searchable_list = [
        ContentOptimization.meta_title,
    ]
    column_sortable_list = [
        "id",
        "title",
        "status",
        "created_at",
        "updated_at",
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "type",
        "is_deleted",
        "created_at",
        "updated_at",
        "resources",
        "spending_events",
        "outgoing_relations",
        "incoming_relations",
        "page_contents",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[ContentOptimization]] = {
        "tenant": lambda m, a: f"{m.tenant.name}" if m.tenant else "-",
        "page_snapshot": lambda m, a: (
            f"Snapshot #{m.page_snapshot.id} ({m.page_snapshot.status})"
            if m.page_snapshot
            else "-"
        ),
        "status": lambda m, a: (
            Markup(f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>')
            if m.status
            else "-"
        ),
        ContentOptimization.meta_title: lambda m, a: (
            f"{m.meta_title[:60]}..." if m.meta_title and len(m.meta_title) > 60 else (m.meta_title or "-")
        ),
        "created_at": lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        "updated_at": lambda m, a: (
            m.updated_at.strftime("%Y-%m-%d %H:%M:%S") if m.updated_at else "-"
        ),
        "related_documents": lambda m, a: _format_related_docs(m),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "title": "Title",
        "status": "Status",
        "focus_keyword": "Focus Keyword",
        ContentOptimization.meta_title: "Meta Title",
        "related_documents": "Related Docs",
        "created_at": "Created",
        "updated_at": "Updated",
        "tenant": "Tenant",
        "page_snapshot": "Snapshot",
    }

    can_create = False
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(
            selectinload(ContentOptimization.tenant),
            selectinload(ContentOptimization.page_snapshot),
            selectinload(Document.outgoing_relations).selectinload(DocumentRelation.target_document),
        )


class DocumentAdmin(TypedModelView[Document], model=Document):
    """Admin interface for the base Document model.

    Shows all document types (Brief, ContentOptimization, etc.) in one view.
    """

    icon = "fa fa-file"
    name = "Document"
    name_plural = "Documents"
    column_list = [
        Document.id,
        Document.type,
        Document.title,
        Document.status,
        Document.focus_keyword,
        "tenant",
        "related_documents",
        Document.created_at,
    ]
    column_searchable_list = [
        Document.title,
        Document.focus_keyword,
        Document.status,
    ]
    column_sortable_list = [
        Document.id,
        Document.type,
        Document.title,
        Document.status,
        Document.created_at,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "is_deleted",
        "created_at",
        "updated_at",
        "resources",
        "spending_events",
        "outgoing_relations",
        "incoming_relations",
    ]

    column_formatters_typed: ClassVar[TypedFormatters[Document]] = {
        "tenant": lambda m, a: f"{m.tenant.name}" if m.tenant else "-",
        Document.type: lambda m, a: m.type.value.replace("_", " ").title() if m.type else "-",
        Document.status: lambda m, a: (
            Markup(f'<span class="badge bg-{m.status.lower()}">{m.status.title()}</span>')
            if m.status
            else "-"
        ),
        Document.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
        "related_documents": lambda m, a: _format_related_docs(m),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        Document.type: "Type",
        Document.title: "Title",
        Document.status: "Status",
        Document.focus_keyword: "Focus Keyword",
        Document.created_at: "Created",
        "tenant": "Tenant",
        "related_documents": "Related Docs",
    }

    can_create = False
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(
            selectinload(Document.tenant),
            selectinload(Document.outgoing_relations).selectinload(DocumentRelation.target_document),
        )


class DocumentRelationAdmin(TypedModelView[DocumentRelation], model=DocumentRelation):
    """Admin interface for DocumentRelation model.

    Shows directed relationships between documents.
    """

    icon = "fa fa-link"
    name = "Document Relation"
    name_plural = "Document Relations"
    column_list = [
        DocumentRelation.id,
        "source_document",
        "target_document",
        DocumentRelation.relation_type,
        DocumentRelation.is_deleted,
        DocumentRelation.created_at,
    ]
    column_sortable_list = [
        DocumentRelation.id,
        DocumentRelation.relation_type,
        DocumentRelation.created_at,
    ]
    column_default_sort = ("id", True)

    form_excluded_columns = [
        "is_deleted",
        "created_at",
        "updated_at",
        "metadata_",
    ]

    @staticmethod
    def _doc_link(doc: Any) -> Markup | str:
        if not doc:
            return "-"
        title = doc.title or "(untitled)"
        doc_type = doc.type.value if doc.type else None
        identity = _DOC_TYPE_TO_ADMIN_IDENTITY.get(doc_type, "document") if doc_type else "document"
        return Markup(f'<a href="/admin/{identity}/details/{doc.id}">{title} (#{doc.id})</a>')

    column_formatters_typed: ClassVar[TypedFormatters[DocumentRelation]] = {
        "source_document": lambda m, a: DocumentRelationAdmin._doc_link(m.source_document),
        "target_document": lambda m, a: DocumentRelationAdmin._doc_link(m.target_document),
        DocumentRelation.relation_type: lambda m, a: (
            m.relation_type.value.replace("_", " ").title() if m.relation_type else "-"
        ),
        DocumentRelation.is_deleted: lambda m, a: "Yes" if m.is_deleted else "No",
        DocumentRelation.created_at: lambda m, a: (
            m.created_at.strftime("%Y-%m-%d %H:%M:%S") if m.created_at else "-"
        ),
    }

    column_labels_typed: ClassVar[Mapping[ColumnKey, str]] = {
        "source_document": "Source",
        "target_document": "Target",
        DocumentRelation.relation_type: "Relation Type",
        DocumentRelation.is_deleted: "Deleted",
        DocumentRelation.created_at: "Created",
    }

    can_create = True
    can_edit = True
    can_delete = True
    can_view_details = True

    def list_query(self, request: Request) -> Select:
        query = super().list_query(request)
        return query.options(
            selectinload(DocumentRelation.source_document),
            selectinload(DocumentRelation.target_document),
        )


def setup_admin(app: FastAPI) -> Admin:
    """Set up admin interface."""

    static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static")

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> Response:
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
        title=f"{settings.PROJECT_NAME} Admin",
        base_url="/admin",  # This ensures admin is mounted at /admin
        templates_dir="templates",  # Optional: for custom templates
    )

    # Register ModelViews
    admin.add_view(UserAdmin)
    admin.add_view(TenantAdmin)
    admin.add_view(TenantUserAdmin)
    admin.add_view(TenantSpendingEventAdmin)
    admin.add_view(TrackedPageAdmin)
    admin.add_view(PageSnapshotAdmin)
    admin.add_view(PerformanceMetricsAdmin)
    admin.add_view(PlacementAdmin)
    admin.add_view(ContentOptimizationAdmin)
    admin.add_view(DocumentAdmin)
    admin.add_view(DocumentRelationAdmin)
    admin.add_view(BriefAdmin)
    admin.add_view(BriefSectionAdmin)
    admin.add_view(SectionTemplateAdmin)

    return admin
