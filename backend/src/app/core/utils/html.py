from collections.abc import Mapping, Sequence
from typing import Any, cast

from bs4 import BeautifulSoup, Tag


def _normalize_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def extract_og_metadata_from_content_analysis(
    content_analysis: Mapping[str, Any],
) -> tuple[str | None, str | None]:
    """Extract OpenGraph title and description from content_analysis."""
    title: str | None = None
    description: str | None = None

    structured_data = content_analysis.get("structured_data")
    if not isinstance(structured_data, dict):
        return None, None

    by_type = structured_data.get("by_type")
    if not isinstance(by_type, dict):
        return None, None

    # Find the OpenGraph bucket case-insensitively
    og_key = next((k for k in by_type.keys() if str(k).lower() == "opengraph"), None)
    if og_key is None:
        return None, None

    og_data = by_type[og_key]

    def from_dict(d: Mapping[str, Any]) -> tuple[str | None, str | None]:
        t = _normalize_str(d.get("og:title") or d.get("title"))
        desc = _normalize_str(d.get("og:description") or d.get("description"))
        return t, desc

    if isinstance(og_data, dict):
        title, description = from_dict(og_data)
    elif isinstance(og_data, Sequence):
        # pick first non-empty from list of dicts
        for item in og_data:
            if isinstance(item, dict):
                t, desc = from_dict(item)
                title = title or t
                description = description or desc
                if title and description:
                    break

    return title, description


def extract_og_metadata_from_html(soup: BeautifulSoup) -> tuple[str | None, str | None]:
    """Extract og:title / og:description from meta tags in HTML."""

    def meta_content(prop_name: str) -> str | None:
        # Some sites put OG values in 'property', others in 'name'
        tag = cast(
            Tag | None,
            soup.find("meta", attrs={"property": prop_name})
            or soup.find("meta", attrs={"name": prop_name}),
        )
        return (
            _normalize_str(tag.get("content")) if tag and tag.get("content") else None
        )

    title = meta_content("og:title")
    description = meta_content("og:description")
    return title, description


def extract_twitter_metadata_from_html(
    soup: BeautifulSoup,
) -> tuple[str | None, str | None]:
    """Extract twitter:title / twitter:description from meta tags in HTML."""

    def meta_content(prop_name: str) -> str | None:
        # Some sites put OG values in 'property', others in 'name'
        tag = cast(
            Tag | None,
            soup.find("meta", attrs={"property": prop_name})
            or soup.find("meta", attrs={"name": prop_name}),
        )
        return (
            _normalize_str(tag.get("content")) if tag and tag.get("content") else None
        )

    title = meta_content("twitter:title")
    description = meta_content("twitter:description")
    return title, description


def extract_plain_metadata_from_html(
    soup: BeautifulSoup,
) -> tuple[str | None, str | None]:
    """Extract <title> and <meta name='description'> only from <head>."""
    head = cast(Tag | None, soup.head or soup.find("head"))
    if head is None:
        # Don't search the body—require <head> strictly for plain metadata
        return None, None

    # Title (head only)
    title = None
    title_tag = head.find("title")
    if title_tag:
        title = _normalize_str(title_tag.get_text())

    # Meta description (head only, case-insensitive match on name)
    description = None
    meta_desc_tag = cast(Tag | None, head.select_one('meta[name="description" i]'))
    if meta_desc_tag and meta_desc_tag.get("content"):
        description = _normalize_str(meta_desc_tag["content"])

    return title, description
