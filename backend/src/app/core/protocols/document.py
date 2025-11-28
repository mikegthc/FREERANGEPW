from typing import Any, Protocol, runtime_checkable

from src.app.models.enums import CountryEnum, LanguageEnum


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
