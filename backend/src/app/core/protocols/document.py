from typing import Any, Protocol, runtime_checkable

from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.models.serp import BriefCompetitor, CompetitorPage
from src.app.models.tracked_page import TrackedPage


@runtime_checkable
class HasAnalysisMetadata(Protocol):
    """Protocol for objects that have analysis metadata."""
    analysis_metadata: dict[str, Any] | None


@runtime_checkable
class HasLanguage(Protocol):
    """Protocol for objects that have language metadata."""
    language: LanguageEnum | None


@runtime_checkable
class HasCountry(Protocol):
    """Protocol for objects that have country metadata."""
    country: CountryEnum | None


@runtime_checkable
class HasFocusKeyword(Protocol):
    """Protocol for objects that have a focus keyword."""
    focus_keyword: str | None


@runtime_checkable
class HasUrl(Protocol):
    """Protocol for objects that have a URL."""

    tracked_pages: list["TrackedPage"]

    async def get_url(self) -> str | None: ...


@runtime_checkable
class HasCompetitorOps(Protocol):
    """Protocol for objects that can add competitors."""

    competitors: list["BriefCompetitor"]

    async def add_competitor(
        self,
        competitor_page: "CompetitorPage",
        is_primary: bool = False,
        source: str = "manual",
    ) -> "BriefCompetitor": ...

    async def update_competitor_rank(
        self, competitor_page_id: int, rank: int
    ) -> None: ...


@runtime_checkable
class SupportsKeywordAnalysis(
    HasAnalysisMetadata,
    HasFocusKeyword,
    HasCompetitorOps,
    Protocol,
):
    """Minimum surface needed for keyword analysis."""

    id: int  # primary key / identifier
