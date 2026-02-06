"""Tests for KeywordPlacementAnalyzer._parse_ai_response method."""

import pytest

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer


@pytest.mark.unit
class TestParseAiResponseValidInput:
    """Tests for successfully parsed AI response lines."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            (
                "1; 10, 20, 30",
                [{"headline_id": 1, "suggestions": [10, 20, 30]}],
            ),
            (
                "5; 42",
                [{"headline_id": 5, "suggestions": [42]}],
            ),
            (
                "1; 10, 20\n2; 30, 40\n3; 50",
                [
                    {"headline_id": 1, "suggestions": [10, 20]},
                    {"headline_id": 2, "suggestions": [30, 40]},
                    {"headline_id": 3, "suggestions": [50]},
                ],
            ),
            (
                "7; ",
                [{"headline_id": 7, "suggestions": []}],
            ),
            (
                "7;",
                [{"headline_id": 7, "suggestions": []}],
            ),
            (
                "  1  ;  10 , 20  ",
                [{"headline_id": 1, "suggestions": [10, 20]}],
            ),
        ],
        ids=[
            "single_line_multiple_suggestions",
            "single_line_single_suggestion",
            "multiple_valid_lines",
            "empty_suggestions_after_semicolon_with_space",
            "empty_suggestions_after_semicolon_no_space",
            "whitespace_around_ids",
        ],
    )
    def test_parse_ai_response_valid_lines_returns_structured_dicts(
        self, analyzer: KeywordPlacementAnalyzer, content: str, expected: list[dict]
    ) -> None:
        result = analyzer._parse_ai_response(content)
        assert result == expected


@pytest.mark.unit
class TestParseAiResponseEmptyAndNone:
    """Tests for empty/None content returning empty list."""

    @pytest.mark.parametrize(
        "content",
        [None, "", "   ", "\n\n"],
        ids=["none", "empty_string", "whitespace_only", "newlines_only"],
    )
    def test_parse_ai_response_empty_content_returns_empty_list(
        self, analyzer: KeywordPlacementAnalyzer, content: str | None
    ) -> None:
        result = analyzer._parse_ai_response(content)
        assert result == []


@pytest.mark.unit
class TestParseAiResponseInvalidLines:
    """Tests for lines that should be skipped."""

    @pytest.mark.parametrize(
        ("content", "expected"),
        [
            ("abc; 10, 20", []),
            ("1 10 20", []),
            ("```", []),
            (
                "1; 10, 20\nabc; 30\n2; 40\nno semicolon here\n```",
                [
                    {"headline_id": 1, "suggestions": [10, 20]},
                    {"headline_id": 2, "suggestions": [40]},
                ],
            ),
            (
                "1; 10, abc, 20",
                [{"headline_id": 1, "suggestions": [10, 20]}],
            ),
            ("1.5; 10, 20", []),
        ],
        ids=[
            "non_integer_headline_id",
            "no_semicolon",
            "markdown_code_block_marker",
            "mixed_valid_invalid_lines",
            "invalid_keyword_ids_among_valid",
            "float_headline_id",
        ],
    )
    def test_parse_ai_response_invalid_lines_skipped(
        self, analyzer: KeywordPlacementAnalyzer, content: str, expected: list[dict]
    ) -> None:
        result = analyzer._parse_ai_response(content)
        assert result == expected
