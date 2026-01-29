"""Tests for HTML metadata extraction utilities.

Tests cover:
- _normalize_str() - string normalization helper
- extract_og_metadata_from_content_analysis() - OpenGraph extraction from content_analysis dict
- extract_og_metadata_from_html() - OpenGraph extraction from BeautifulSoup
- extract_twitter_metadata_from_html() - Twitter card extraction from BeautifulSoup
- extract_plain_metadata_from_html() - Plain title/description extraction from BeautifulSoup
"""

from typing import Any

import pytest
from bs4 import BeautifulSoup

from src.app.core.utils.html import (
    _normalize_str,
    extract_og_metadata_from_content_analysis,
    extract_og_metadata_from_html,
    extract_plain_metadata_from_html,
    extract_twitter_metadata_from_html,
)


# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def html_with_og_metadata() -> str:
    """HTML document with OpenGraph metadata."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta property="og:title" content="OpenGraph Title">
        <meta property="og:description" content="OpenGraph Description">
        <title>Page Title</title>
    </head>
    <body><p>Content</p></body>
    </html>
    """


@pytest.fixture
def html_with_twitter_metadata() -> str:
    """HTML document with Twitter card metadata."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <meta name="twitter:title" content="Twitter Title">
        <meta name="twitter:description" content="Twitter Description">
        <title>Page Title</title>
    </head>
    <body><p>Content</p></body>
    </html>
    """


@pytest.fixture
def html_with_plain_metadata() -> str:
    """HTML document with plain title and meta description."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Plain Page Title</title>
        <meta name="description" content="Plain meta description">
    </head>
    <body><p>Content</p></body>
    </html>
    """


@pytest.fixture
def html_with_all_metadata() -> str:
    """HTML document with all types of metadata."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Plain Title</title>
        <meta name="description" content="Plain Description">
        <meta property="og:title" content="OG Title">
        <meta property="og:description" content="OG Description">
        <meta name="twitter:title" content="Twitter Title">
        <meta name="twitter:description" content="Twitter Description">
    </head>
    <body><p>Content</p></body>
    </html>
    """


@pytest.fixture
def content_analysis_with_og() -> dict[str, Any]:
    """Content analysis dict with OpenGraph data."""
    return {
        "structured_data": {
            "by_type": {
                "OpenGraph": {
                    "og:title": "OG Title from Analysis",
                    "og:description": "OG Description from Analysis",
                }
            }
        }
    }


# ============================================================================
# Tests for _normalize_str
# ============================================================================


@pytest.mark.unit
class TestNormalizeStr:
    """Tests for _normalize_str helper function."""

    @pytest.mark.parametrize(
        ("input_value", "expected"),
        [
            ("hello", "hello"),
            ("  hello  ", "hello"),
            ("hello world", "hello world"),
            ("  hello   world  ", "hello   world"),
            ("\n\thello\t\n", "hello"),
        ],
        ids=["simple", "with_spaces", "with_space_inside", "mixed_spaces", "with_whitespace"],
    )
    def test_normalize_str_valid_strings(self, input_value: str, expected: str) -> None:
        """Test normalization of valid strings."""
        assert _normalize_str(input_value) == expected

    @pytest.mark.parametrize(
        ("input_value",),
        [
            (None,),
            ("",),
            ("   ",),
            ("\t\n",),
        ],
        ids=["none", "empty", "spaces_only", "whitespace_only"],
    )
    def test_normalize_str_returns_none(self, input_value: Any) -> None:
        """Test that empty/whitespace values return None."""
        assert _normalize_str(input_value) is None

    @pytest.mark.parametrize(
        ("input_value", "expected"),
        [
            (123, "123"),
            (45.67, "45.67"),
            (True, "True"),
            (["a", "b"], "['a', 'b']"),
        ],
        ids=["int", "float", "bool", "list"],
    )
    def test_normalize_str_converts_types(self, input_value: Any, expected: str) -> None:
        """Test that non-string values are converted to strings."""
        assert _normalize_str(input_value) == expected


# ============================================================================
# Tests for extract_og_metadata_from_content_analysis
# ============================================================================


@pytest.mark.unit
class TestExtractOgMetadataFromContentAnalysis:
    """Tests for extract_og_metadata_from_content_analysis function."""

    def test_extract_og_standard_format(
        self, content_analysis_with_og: dict[str, Any]
    ) -> None:
        """Test extraction from standard content_analysis format."""
        title, description = extract_og_metadata_from_content_analysis(
            content_analysis_with_og
        )

        assert title == "OG Title from Analysis"
        assert description == "OG Description from Analysis"

    def test_extract_og_case_insensitive_key(self) -> None:
        """Test that OpenGraph key matching is case-insensitive."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "opengraph": {  # lowercase
                        "og:title": "Lowercase Key Title",
                        "og:description": "Lowercase Key Description",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Lowercase Key Title"
        assert description == "Lowercase Key Description"

    @pytest.mark.parametrize(
        ("og_key",),
        [
            ("OpenGraph",),
            ("opengraph",),
            ("OPENGRAPH",),
            ("OpenGRAPH",),
        ],
        ids=["mixed_case", "lowercase", "uppercase", "random_case"],
    )
    def test_extract_og_various_case_formats(self, og_key: str) -> None:
        """Test extraction with various case formats for OpenGraph key."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    og_key: {
                        "og:title": "Title",
                        "og:description": "Description",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Title"
        assert description == "Description"

    def test_extract_og_from_list_format(self) -> None:
        """Test extraction when OpenGraph data is in list format."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": [
                        {"og:title": "First Title", "og:description": "First Desc"},
                        {"og:title": "Second Title", "og:description": "Second Desc"},
                    ]
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "First Title"
        assert description == "First Desc"

    def test_extract_og_from_list_picks_first_nonempty(self) -> None:
        """Test that first non-empty values are picked from list."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": [
                        {"og:title": None, "og:description": ""},
                        {"og:title": "Second Title", "og:description": "Second Desc"},
                    ]
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Second Title"
        assert description == "Second Desc"

    def test_extract_og_fallback_to_title_without_prefix(self) -> None:
        """Test fallback to 'title' key when 'og:title' is missing."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": {
                        "title": "Fallback Title",
                        "description": "Fallback Description",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Fallback Title"
        assert description == "Fallback Description"

    def test_extract_og_prefers_og_prefix(self) -> None:
        """Test that og: prefixed keys are preferred over unprefixed."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": {
                        "og:title": "OG Prefixed Title",
                        "title": "Unprefixed Title",
                        "og:description": "OG Prefixed Desc",
                        "description": "Unprefixed Desc",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "OG Prefixed Title"
        assert description == "OG Prefixed Desc"

    @pytest.mark.parametrize(
        ("content_analysis",),
        [
            ({},),
            ({"structured_data": None},),
            ({"structured_data": {}},),
            ({"structured_data": {"by_type": None}},),
            ({"structured_data": {"by_type": {}}},),
            ({"other_key": "value"},),
        ],
        ids=[
            "empty_dict",
            "structured_data_none",
            "structured_data_empty",
            "by_type_none",
            "by_type_empty",
            "missing_structured_data",
        ],
    )
    def test_extract_og_returns_none_for_invalid_input(
        self, content_analysis: dict[str, Any]
    ) -> None:
        """Test that None is returned for invalid/missing data structures."""
        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title is None
        assert description is None

    def test_extract_og_no_opengraph_key(self) -> None:
        """Test when OpenGraph key is missing from by_type."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "JsonLd": {"@type": "Article"},
                    "Microdata": {"itemtype": "Product"},
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title is None
        assert description is None

    def test_extract_og_partial_data_title_only(self) -> None:
        """Test extraction when only title is present."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": {
                        "og:title": "Only Title",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Only Title"
        assert description is None

    def test_extract_og_partial_data_description_only(self) -> None:
        """Test extraction when only description is present."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": {
                        "og:description": "Only Description",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title is None
        assert description == "Only Description"

    def test_extract_og_whitespace_values_normalized(self) -> None:
        """Test that whitespace in values is properly normalized."""
        content_analysis = {
            "structured_data": {
                "by_type": {
                    "OpenGraph": {
                        "og:title": "  Whitespace Title  ",
                        "og:description": "\n\tWhitespace Desc\t\n",
                    }
                }
            }
        }

        title, description = extract_og_metadata_from_content_analysis(content_analysis)

        assert title == "Whitespace Title"
        assert description == "Whitespace Desc"


# ============================================================================
# Tests for extract_og_metadata_from_html
# ============================================================================


@pytest.mark.unit
class TestExtractOgMetadataFromHtml:
    """Tests for extract_og_metadata_from_html function."""

    def test_extract_og_property_attribute(
        self, html_with_og_metadata: str
    ) -> None:
        """Test extraction from meta tags with property attribute."""
        soup = BeautifulSoup(html_with_og_metadata, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title == "OpenGraph Title"
        assert description == "OpenGraph Description"

    def test_extract_og_name_attribute(self) -> None:
        """Test extraction from meta tags with name attribute."""
        html = """
        <html>
        <head>
            <meta name="og:title" content="OG Title via Name">
            <meta name="og:description" content="OG Desc via Name">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title == "OG Title via Name"
        assert description == "OG Desc via Name"

    def test_extract_og_prefers_property_over_name(self) -> None:
        """Test that property attribute is preferred over name."""
        html = """
        <html>
        <head>
            <meta property="og:title" content="Property Title">
            <meta name="og:title" content="Name Title">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title == "Property Title"

    def test_extract_og_no_metadata(self) -> None:
        """Test when no OG metadata is present."""
        html = """
        <html>
        <head>
            <title>Just a Title</title>
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_og_empty_content(self) -> None:
        """Test when OG meta tags have empty content."""
        html = """
        <html>
        <head>
            <meta property="og:title" content="">
            <meta property="og:description" content="   ">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_og_missing_content_attribute(self) -> None:
        """Test when OG meta tags are missing content attribute."""
        html = """
        <html>
        <head>
            <meta property="og:title">
            <meta property="og:description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_og_partial_title_only(self) -> None:
        """Test extraction when only og:title is present."""
        html = """
        <html>
        <head>
            <meta property="og:title" content="Only OG Title">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title == "Only OG Title"
        assert description is None

    def test_extract_og_partial_description_only(self) -> None:
        """Test extraction when only og:description is present."""
        html = """
        <html>
        <head>
            <meta property="og:description" content="Only OG Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        assert title is None
        assert description == "Only OG Description"

    def test_extract_og_in_body_still_found(self) -> None:
        """Test that OG tags in body are still found by BeautifulSoup."""
        html = """
        <html>
        <head></head>
        <body>
            <meta property="og:title" content="OG in Body">
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_og_metadata_from_html(soup)

        # BeautifulSoup.find() searches entire document
        assert title == "OG in Body"

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            ("  Spaces Around  ", "Spaces Around"),
            ("\nNewlines\n", "Newlines"),
            ("\t\tTabs\t\t", "Tabs"),
            ("  Mixed \n\t Whitespace  ", "Mixed \n\t Whitespace"),
        ],
        ids=["spaces", "newlines", "tabs", "mixed"],
    )
    def test_extract_og_whitespace_handling(
        self, content: str, expected: str
    ) -> None:
        """Test whitespace handling in OG content."""
        html = f"""
        <html>
        <head>
            <meta property="og:title" content="{content}">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, _ = extract_og_metadata_from_html(soup)

        assert title == expected


# ============================================================================
# Tests for extract_twitter_metadata_from_html
# ============================================================================


@pytest.mark.unit
class TestExtractTwitterMetadataFromHtml:
    """Tests for extract_twitter_metadata_from_html function."""

    def test_extract_twitter_name_attribute(
        self, html_with_twitter_metadata: str
    ) -> None:
        """Test extraction from meta tags with name attribute."""
        soup = BeautifulSoup(html_with_twitter_metadata, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title == "Twitter Title"
        assert description == "Twitter Description"

    def test_extract_twitter_property_attribute(self) -> None:
        """Test extraction from meta tags with property attribute."""
        html = """
        <html>
        <head>
            <meta property="twitter:title" content="Twitter Property Title">
            <meta property="twitter:description" content="Twitter Property Desc">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title == "Twitter Property Title"
        assert description == "Twitter Property Desc"

    def test_extract_twitter_no_metadata(self) -> None:
        """Test when no Twitter metadata is present."""
        html = """
        <html>
        <head>
            <title>Just a Title</title>
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_twitter_empty_content(self) -> None:
        """Test when Twitter meta tags have empty content."""
        html = """
        <html>
        <head>
            <meta name="twitter:title" content="">
            <meta name="twitter:description" content="   ">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_twitter_partial_title_only(self) -> None:
        """Test extraction when only twitter:title is present."""
        html = """
        <html>
        <head>
            <meta name="twitter:title" content="Only Twitter Title">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title == "Only Twitter Title"
        assert description is None

    def test_extract_twitter_partial_description_only(self) -> None:
        """Test extraction when only twitter:description is present."""
        html = """
        <html>
        <head>
            <meta name="twitter:description" content="Only Twitter Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_twitter_metadata_from_html(soup)

        assert title is None
        assert description == "Only Twitter Description"

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            ("  Spaces Around  ", "Spaces Around"),
            ("\nNewlines\n", "Newlines"),
            ("\t\tTabs\t\t", "Tabs"),
        ],
        ids=["spaces", "newlines", "tabs"],
    )
    def test_extract_twitter_whitespace_handling(
        self, content: str, expected: str
    ) -> None:
        """Test whitespace handling in Twitter content."""
        html = f"""
        <html>
        <head>
            <meta name="twitter:title" content="{content}">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, _ = extract_twitter_metadata_from_html(soup)

        assert title == expected


# ============================================================================
# Tests for extract_plain_metadata_from_html
# ============================================================================


@pytest.mark.unit
class TestExtractPlainMetadataFromHtml:
    """Tests for extract_plain_metadata_from_html function."""

    def test_extract_plain_standard(
        self, html_with_plain_metadata: str
    ) -> None:
        """Test extraction of standard title and meta description."""
        soup = BeautifulSoup(html_with_plain_metadata, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title == "Plain Page Title"
        assert description == "Plain meta description"

    def test_extract_plain_no_head(self) -> None:
        """Test that None is returned when no head element exists."""
        html = """
        <html>
        <body>
            <title>Title in Body</title>
            <meta name="description" content="Desc in Body">
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        # Strictly requires <head>
        assert title is None
        assert description is None

    def test_extract_plain_empty_head(self) -> None:
        """Test when head exists but is empty."""
        html = """
        <html>
        <head></head>
        <body></body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title is None
        assert description is None

    def test_extract_plain_title_only(self) -> None:
        """Test extraction when only title is present."""
        html = """
        <html>
        <head>
            <title>Only Title</title>
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title == "Only Title"
        assert description is None

    def test_extract_plain_description_only(self) -> None:
        """Test extraction when only meta description is present."""
        html = """
        <html>
        <head>
            <meta name="description" content="Only Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title is None
        assert description == "Only Description"

    def test_extract_plain_case_insensitive_description(self) -> None:
        """Test that meta description name matching is case-insensitive."""
        html = """
        <html>
        <head>
            <meta name="Description" content="Case Insensitive">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert description == "Case Insensitive"

    @pytest.mark.parametrize(
        ("name_attr",),
        [
            ("description",),
            ("Description",),
            ("DESCRIPTION",),
            ("DeScRiPtIoN",),
        ],
        ids=["lowercase", "capitalized", "uppercase", "mixed"],
    )
    def test_extract_plain_various_description_cases(
        self, name_attr: str
    ) -> None:
        """Test meta description extraction with various case formats."""
        html = f"""
        <html>
        <head>
            <meta name="{name_attr}" content="Test Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        _, description = extract_plain_metadata_from_html(soup)

        assert description == "Test Description"

    def test_extract_plain_empty_title(self) -> None:
        """Test when title tag exists but is empty."""
        html = """
        <html>
        <head>
            <title></title>
            <meta name="description" content="Has Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title is None
        assert description == "Has Description"

    def test_extract_plain_whitespace_title(self) -> None:
        """Test when title contains only whitespace."""
        html = """
        <html>
        <head>
            <title>   </title>
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert title is None

    def test_extract_plain_empty_description_content(self) -> None:
        """Test when meta description has empty content."""
        html = """
        <html>
        <head>
            <meta name="description" content="">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert description is None

    def test_extract_plain_missing_content_attribute(self) -> None:
        """Test when meta description is missing content attribute."""
        html = """
        <html>
        <head>
            <meta name="description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, description = extract_plain_metadata_from_html(soup)

        assert description is None

    @pytest.mark.parametrize(
        ("title_content", "expected"),
        [
            ("  Spaces  ", "Spaces"),
            ("\n\tNewlines and Tabs\t\n", "Newlines and Tabs"),
            ("Normal Title", "Normal Title"),
        ],
        ids=["spaces", "whitespace", "normal"],
    )
    def test_extract_plain_title_whitespace_handling(
        self, title_content: str, expected: str
    ) -> None:
        """Test whitespace handling in title extraction."""
        html = f"""
        <html>
        <head>
            <title>{title_content}</title>
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, _ = extract_plain_metadata_from_html(soup)

        assert title == expected

    def test_extract_plain_ignores_body_title(self) -> None:
        """Test that title tags in body are ignored."""
        html = """
        <html>
        <head>
            <title>Head Title</title>
        </head>
        <body>
            <title>Body Title</title>
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        title, _ = extract_plain_metadata_from_html(soup)

        # Should get head title, not body
        assert title == "Head Title"

    def test_extract_plain_ignores_body_meta(self) -> None:
        """Test that meta description in body is ignored."""
        html = """
        <html>
        <head>
            <meta name="description" content="Head Description">
        </head>
        <body>
            <meta name="description" content="Body Description">
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        _, description = extract_plain_metadata_from_html(soup)

        # Should get head description, not body
        assert description == "Head Description"


# ============================================================================
# Integration Tests - All Extractors Together
# ============================================================================


@pytest.mark.unit
class TestMetadataExtractorIntegration:
    """Integration tests for using multiple extractors together."""

    def test_all_extractors_on_complete_html(
        self, html_with_all_metadata: str
    ) -> None:
        """Test all extractors on HTML with all metadata types."""
        soup = BeautifulSoup(html_with_all_metadata, "html.parser")

        og_title, og_desc = extract_og_metadata_from_html(soup)
        twitter_title, twitter_desc = extract_twitter_metadata_from_html(soup)
        plain_title, plain_desc = extract_plain_metadata_from_html(soup)

        assert og_title == "OG Title"
        assert og_desc == "OG Description"
        assert twitter_title == "Twitter Title"
        assert twitter_desc == "Twitter Description"
        assert plain_title == "Plain Title"
        assert plain_desc == "Plain Description"

    def test_extractors_on_minimal_html(self) -> None:
        """Test all extractors on minimal HTML document."""
        html = "<html><head></head><body></body></html>"
        soup = BeautifulSoup(html, "html.parser")

        og_title, og_desc = extract_og_metadata_from_html(soup)
        twitter_title, twitter_desc = extract_twitter_metadata_from_html(soup)
        plain_title, plain_desc = extract_plain_metadata_from_html(soup)

        assert og_title is None
        assert og_desc is None
        assert twitter_title is None
        assert twitter_desc is None
        assert plain_title is None
        assert plain_desc is None

    def test_fallback_chain_og_to_twitter_to_plain(self) -> None:
        """Test a common fallback pattern: OG -> Twitter -> Plain."""
        html = """
        <html>
        <head>
            <title>Plain Title</title>
            <meta name="description" content="Plain Description">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        # Try OG first
        title, desc = extract_og_metadata_from_html(soup)

        # Fall back to Twitter if OG not found
        if title is None:
            title, _ = extract_twitter_metadata_from_html(soup)
        if desc is None:
            _, desc = extract_twitter_metadata_from_html(soup)

        # Fall back to plain if still not found
        if title is None:
            title, _ = extract_plain_metadata_from_html(soup)
        if desc is None:
            _, desc = extract_plain_metadata_from_html(soup)

        assert title == "Plain Title"
        assert desc == "Plain Description"

    def test_real_world_html_example(self) -> None:
        """Test with a more realistic HTML document structure."""
        html = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Example Website - Home</title>
            <meta name="description" content="Welcome to our example website. We offer great services.">
            <meta property="og:title" content="Example Website">
            <meta property="og:description" content="Discover our amazing services and products.">
            <meta property="og:type" content="website">
            <meta property="og:url" content="https://example.com">
            <meta name="twitter:card" content="summary_large_image">
            <meta name="twitter:title" content="Example Website | Home">
            <meta name="twitter:description" content="Check out Example Website for great deals!">
            <link rel="canonical" href="https://example.com">
        </head>
        <body>
            <h1>Welcome</h1>
            <p>Content goes here...</p>
        </body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        og_title, og_desc = extract_og_metadata_from_html(soup)
        twitter_title, twitter_desc = extract_twitter_metadata_from_html(soup)
        plain_title, plain_desc = extract_plain_metadata_from_html(soup)

        assert og_title == "Example Website"
        assert og_desc == "Discover our amazing services and products."
        assert twitter_title == "Example Website | Home"
        assert twitter_desc == "Check out Example Website for great deals!"
        assert plain_title == "Example Website - Home"
        assert plain_desc == "Welcome to our example website. We offer great services."

    def test_malformed_html_handling(self) -> None:
        """Test that extractors handle malformed HTML gracefully."""
        html = """
        <html>
        <head
            <title>Broken Title</title>
            <meta name="description" content="Broken Desc">
        </head>
        <body>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        # Should not raise, may return None or partial results
        og_title, og_desc = extract_og_metadata_from_html(soup)
        twitter_title, twitter_desc = extract_twitter_metadata_from_html(soup)
        plain_title, plain_desc = extract_plain_metadata_from_html(soup)

        # BeautifulSoup handles malformed HTML, results depend on parser
        # Just ensure no exceptions are raised
        assert isinstance(og_title, (str, type(None)))
        assert isinstance(og_desc, (str, type(None)))
        assert isinstance(twitter_title, (str, type(None)))
        assert isinstance(twitter_desc, (str, type(None)))
        assert isinstance(plain_title, (str, type(None)))
        assert isinstance(plain_desc, (str, type(None)))

    def test_special_characters_in_metadata(self) -> None:
        """Test handling of special characters in metadata."""
        html = """
        <html>
        <head>
            <title>Title with &amp; ampersand &lt;tags&gt;</title>
            <meta name="description" content="Description with &quot;quotes&quot; and 'apostrophes'">
            <meta property="og:title" content="OG with émojis 🎉 and ümlaut">
        </head>
        </html>
        """
        soup = BeautifulSoup(html, "html.parser")

        og_title, _ = extract_og_metadata_from_html(soup)
        plain_title, plain_desc = extract_plain_metadata_from_html(soup)

        # BeautifulSoup decodes HTML entities
        assert plain_title == "Title with & ampersand <tags>"
        assert plain_desc == 'Description with "quotes" and \'apostrophes\''
        assert og_title == "OG with émojis 🎉 and ümlaut"
