from enum import Enum
from typing import Any, Self


class CaseInsensitiveEnum(str, Enum):
    @classmethod
    def _missing_(cls, value: Any) -> Self | None:
        value = value.lower()
        for member in cls:
            if member.lower() == value:
                return member
        return None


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


class CountryEnum(CaseInsensitiveEnum):
    """Two-letter country codes for SERPAPI.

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

    def alpha3(self) -> str:
        """Return the three-letter country code."""
        return {
            "DE": "DEU",
            "CZ": "CZE",
            "AU": "AUS",
            "CH": "CHE",
            "FR": "FRA",
            "US": "USA",
            "UK": "GBR",
            "ES": "ESP",
            "IT": "ITA",
            "NL": "NLD",
            "PL": "POL",
            "AT": "AUT",
            "IE": "IRL",
        }[self.value.upper()]


class LanguageEnum(CaseInsensitiveEnum):
    """Two-letter language codes for SERPAPI.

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


class DocumentType(str, Enum):
    """Document types for SEO content."""

    BRIEF = "brief"
    CONTENT_OPTIMIZATION = "content_optimization"
    KEYWORD_ANALYSIS = "keyword_analysis"
    COMPETITOR_ANALYSIS = "competitor_analysis"


class RewriteOperation(Enum):
    MAKE_LONGER = "make it longer"
    MAKE_SHORTER = "make it shorter"
    REWRITE = "rewrite"
    REWRITE_WITH_KEYWORDS = "rewrite with keywords"
    CUSTOM = "custom"
    GENERATE = "generate"


class GenerateOperation(Enum):
    CONTINUE_WRITING = "continue writing"
    GENERATE_WITH_KEYWORDS = "generate with keywords"
    GENERATE_SUMMARY = "generate summary"
    GENERATE_SECTION = "generate section for heading"
    GENERATE_FAQ = "generate faq"
    CUSTOM = "custom"


class MetadataType(str, Enum):
    TITLE = "title"
    DESCRIPTION = "description"


__all__ = [
    "UserRole",
    "TenantRole",
    "PageType",
    "PageStatus",
    "CountryEnum",
    "LanguageEnum",
    "DocumentType",
    "RewriteOperation",
    "MetadataType",
]
