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
    PRODUCT = "PRODUCT"
    ARTICLE = "ARTICLE"
    LANDING = "LANDING"
    CATEGORY = "CATEGORY"
    BLOG = "BLOG"
    # Add other page types as needed

class PageStatus(Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"
    DRAFT = "DRAFT"
    # Add other status values as needed

class LanguageEnum(Enum):
    EN = "EN"
    FR = "FR"
    ES = "ES"
    DE = "DE"
    IT = "IT"
    # Add other languages as needed

__all__ = ["UserRole", "TenantRole", "PageType", "PageStatus", "LanguageEnum"]
