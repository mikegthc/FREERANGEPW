from enum import Enum

class UserRole(Enum):
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"

class TenantRole(Enum):
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"

class PageType(Enum):
    PRODUCT = "product"
    ARTICLE = "article"
    LANDING = "landing"
    # Add other page types as needed

class PageStatus(Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"
    DRAFT = "draft"
    # Add other status values as needed

class LanguageEnum(Enum):
    EN = "en"
    FR = "fr"
    ES = "es"
    # Add other languages as needed

__all__ = ["UserRole", "TenantRole", "PageType", "PageStatus", "LanguageEnum"]
