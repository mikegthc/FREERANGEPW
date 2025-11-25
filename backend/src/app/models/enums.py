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
    CHANGE_TONE_AUTHORITATIVE = "change tone to authoritative"
    CHANGE_TONE_EMPATHETIC = "change tone to empathetic"
    CHANGE_TONE_INFORMATIVE = "change tone to informative"
    CHANGE_TONE_INFORMAL = "change tone to informal"
    CHANGE_TONE_INSPIRATIONAL = "change tone to inspirational"
    CHANGE_TONE_FORMAL = "change tone to formal"
    CHANGE_TONE_FRIENDLY = "change tone to friendly"
    CHANGE_TONE_PERSUASIVE = "change tone to persuasive"
    CHANGE_TONE_PROMOTIONAL = "change tone to promotional"
    REWRITE = "rewrite"
    REWRITE_WITH_KEYWORDS = "rewrite with keywords"
    CUSTOM = "custom"
    GENERATE = "generate"


class GenerateOperation(Enum):
    CONTINUE_WRITING = "continue writing"
    GENERATE_WITH_KEYWORDS = "generate with keywords"
    GENERATE_SUMMARY = "generate summary"
    GENERATE_HEADING = "generate heading for section"
    GENERATE_FAQ = "generate faq"
    CUSTOM = "custom"


class RankabilityLabel(str, Enum):
    QUICK_WIN = "Quick Win"
    FAIRLY_MODERATE = "Fairly Moderate"
    MODERATE = "Moderate"
    FAIRLY_COMPETITIVE = "Fairly Competitive"
    COMPETITIVE = "Competitive"

    @classmethod
    def classify(cls, score: float) -> "RankabilityLabel":
        if score >= 75:
            return cls.QUICK_WIN
        elif score >= 73:
            return cls.FAIRLY_MODERATE
        elif score >= 50:
            return cls.MODERATE
        elif score >= 48:
            return cls.FAIRLY_COMPETITIVE
        else:
            return cls.COMPETITIVE


class OpportunityLabel(str, Enum):
    HIGH_IMPACT_OPPORTUNITY = "High Impact Opportunity"
    FAIR_IMPACT_OPPORTUNITY = "Fair Impact Opportunity"
    GOOD_SUPPORTING_KEYWORD = "Good Supporting Keyword"
    FAIRLY_GOOD_SUPPORTING_KEYWORD = "Fairly Good Supporting Keyword"
    NICHE_LOW_IMPACT_OPPORTUNITY = "Niche / Low Impact"

    @classmethod
    def classify(cls, score: float) -> "OpportunityLabel":
        if score >= 75:
            return cls.HIGH_IMPACT_OPPORTUNITY
        elif score >= 73:
            return cls.FAIR_IMPACT_OPPORTUNITY
        elif score >= 50:
            return cls.GOOD_SUPPORTING_KEYWORD
        elif score >= 48:
            return cls.FAIRLY_GOOD_SUPPORTING_KEYWORD
        else:
            return cls.NICHE_LOW_IMPACT_OPPORTUNITY


class StrategicFitLabel(str, Enum):
    CORE_KEYWORD = "Core Keyword For This Page"
    SUPPORTING_KEYWORD = "Supporting / Subtopic Keyword"
    NOT_RECOMMENDED_KEYWORD = "Consider Another Page / Article"

    @classmethod
    def classify(cls, score: float) -> "StrategicFitLabel":
        if score >= 80:
            return cls.CORE_KEYWORD
        elif score >= 50:
            return cls.SUPPORTING_KEYWORD
        else:
            return cls.NOT_RECOMMENDED_KEYWORD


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
