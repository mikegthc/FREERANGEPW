from enum import Enum


class UserRole(str, Enum):
    """User roles in the system"""
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"
    VIEWER = "viewer"


class TenantRole(str, Enum):
    """User roles within a tenant"""
    ADMIN = "admin"  # Can manage tenant settings, projects, and users
    MANAGER = "manager"  # Can manage projects and pages
    MEMBER = "member"  # Can view and create briefs
    VIEWER = "viewer"  # Read-only access


class PageType(str, Enum):
    """Type options for tracked pages"""
    PRODUCT = "product"
    CATEGORY = "category"
    BLOG = "blog"
    LANDING = "landing"
    OTHER = "other"


class PageStatus(str, Enum):
    """Status options for tracked pages"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DRAFT = "draft"
    ARCHIVED = "archived"


class LanguageEnum(str, Enum):
    """ISO 639-1 language codes for commonly used languages"""
    EN = "en"
    DE = "de"
    FR = "fr"
    IT = "it"
    ES = "es"
    # Add more as needed
