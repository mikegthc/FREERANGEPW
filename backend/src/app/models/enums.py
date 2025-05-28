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


class PageStatus(Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"
    DRAFT = "DRAFT"


class CountryEnum(Enum):
    """
    Two-letter country codes for SERPAPI.
    Reference: https://serpapi.com/google-countries
    """

    DE = "DE"  # Germany
    CZ = "CZ"  # Czech Republic
    AU = "AU"  # Australia
    CH = "CH"  # Switzerland
    FR = "FR"  # France
    US = "US"  # United States
    UK = "UK"  # United Kingdom
    ES = "ES"  # Spain
    IT = "IT"  # Italy
    NL = "NL"  # Netherlands
    PL = "PL"  # Poland
    AT = "AT"  # Austria
    IE = "IE"  # Ireland


class LanguageEnum(Enum):
    """
    Two-letter language codes for SERPAPI.
    Reference: https://serpapi.com/google-languages
    """

    DE = "de"  # German
    CS = "cs"  # Czech
    EN = "en"  # English
    FR = "fr"  # French
    ES = "es"  # Spanish
    IT = "it"  # Italian
    NL = "nl"  # Dutch
    PL = "pl"  # Polish


__all__ = ["UserRole", "TenantRole", "PageType", "PageStatus", "CountryEnum", "LanguageEnum"]
