"""Tests for RAG service utility functions."""

import pytest

from src.app.services.rag_service import _normalize_text, dedupe_results_by_text


@pytest.mark.unit
class TestNormalizeText:
    """Tests for _normalize_text function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("Hello World", "hello world"),
            ("UPPERCASE", "uppercase"),
            ("MiXeD cAsE", "mixed case"),
        ],
    )
    def test_normalize_text_lowercases_input(
        self,
        input_text: str,
        expected: str,
    ) -> None:
        """Test that _normalize_text converts input to lowercase."""
        assert _normalize_text(input_text) == expected

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("  leading", "leading"),
            ("trailing  ", "trailing"),
            ("  both  ", "both"),
            ("   multiple   spaces   ", "multiple spaces"),
        ],
    )
    def test_normalize_text_handles_whitespace(
        self,
        input_text: str,
        expected: str,
    ) -> None:
        """Test that _normalize_text trims and collapses whitespace."""
        assert _normalize_text(input_text) == expected

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("multiple   internal   spaces", "multiple internal spaces"),
            ("tabs\t\there", "tabs here"),
            ("newlines\n\nhere", "newlines here"),
            ("mixed\t \nwhitespace", "mixed whitespace"),
        ],
    )
    def test_normalize_text_collapses_internal_whitespace(
        self,
        input_text: str,
        expected: str,
    ) -> None:
        """Test that _normalize_text collapses internal whitespace to single space."""
        assert _normalize_text(input_text) == expected

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("café", "café"),
            ("naïve", "naïve"),
            ("résumé", "résumé"),
            ("ﬁ ligature", "fi ligature"),
        ],
    )
    def test_normalize_text_handles_unicode(
        self,
        input_text: str,
        expected: str,
    ) -> None:
        """Test that _normalize_text normalizes Unicode characters."""
        assert _normalize_text(input_text) == expected

    def test_normalize_text_handles_empty_string(self) -> None:
        """Test that _normalize_text handles empty string input."""
        assert _normalize_text("") == ""

    def test_normalize_text_handles_none_coerced_to_empty(self) -> None:
        """Test that _normalize_text handles None input by coercing to empty."""
        assert _normalize_text(None) == ""

    def test_normalize_text_handles_whitespace_only_input(self) -> None:
        """Test that _normalize_text handles whitespace-only input."""
        assert _normalize_text("   \t\n  ") == ""


@pytest.mark.unit
class TestDedupeResultsByText:
    """Tests for dedupe_results_by_text function."""

    def test_dedupe_returns_empty_list_for_empty_input(self) -> None:
        """Test that dedupe_results_by_text returns empty list for empty input."""
        assert dedupe_results_by_text([]) == []

    def test_dedupe_keeps_single_result_unchanged(self) -> None:
        """Test that dedupe_results_by_text keeps single result unchanged."""
        results = [{"text": "single result", "score": 0.9}]

        output = dedupe_results_by_text(results)

        assert output == [{"text": "single result", "score": 0.9}]

    def test_dedupe_removes_exact_duplicates(self) -> None:
        """Test that dedupe_results_by_text removes exact text duplicates."""
        results = [
            {"text": "duplicate text", "score": 0.8},
            {"text": "duplicate text", "score": 0.7},
            {"text": "unique text", "score": 0.6},
        ]

        output = dedupe_results_by_text(results)

        texts = [r["text"] for r in output]
        assert texts.count("duplicate text") == 1
        assert "unique text" in texts

    def test_dedupe_keeps_highest_score_for_duplicates(self) -> None:
        """Test that dedupe_results_by_text keeps the result with highest score."""
        results = [
            {"text": "same content", "score": 0.5},
            {"text": "same content", "score": 0.9},
            {"text": "same content", "score": 0.7},
        ]

        output = dedupe_results_by_text(results)

        assert output == [{"text": "same content", "score": 0.9}]

    def test_dedupe_is_case_insensitive(self) -> None:
        """Test that dedupe_results_by_text treats different cases as same text."""
        results = [
            {"text": "Same Text", "score": 0.8},
            {"text": "same text", "score": 0.9},
            {"text": "SAME TEXT", "score": 0.7},
        ]

        output = dedupe_results_by_text(results)

        assert len(output) == 1
        assert output[0]["score"] == 0.9

    def test_dedupe_normalizes_whitespace(self) -> None:
        """Test that dedupe_results_by_text normalizes whitespace for comparison."""
        results = [
            {"text": "text with   spaces", "score": 0.6},
            {"text": "text with spaces", "score": 0.9},
            {"text": "  text with spaces  ", "score": 0.7},
        ]

        output = dedupe_results_by_text(results)

        assert len(output) == 1
        assert output[0]["score"] == 0.9

    def test_dedupe_skips_empty_text(self) -> None:
        """Test that dedupe_results_by_text skips results with empty text."""
        results = [
            {"text": "", "score": 0.9},
            {"text": "   ", "score": 0.8},
            {"text": "valid text", "score": 0.7},
        ]

        output = dedupe_results_by_text(results)

        assert output == [{"text": "valid text", "score": 0.7}]

    def test_dedupe_handles_none_score(self) -> None:
        """Test that dedupe_results_by_text handles None scores."""
        results = [
            {"text": "same", "score": None},
            {"text": "same", "score": 0.5},
        ]

        output = dedupe_results_by_text(results)

        assert output == [{"text": "same", "score": 0.5}]

    def test_dedupe_handles_missing_score_key(self) -> None:
        """Test that dedupe_results_by_text handles results without score key."""
        results = [
            {"text": "no score"},
            {"text": "has score", "score": 0.8},
        ]

        output = dedupe_results_by_text(results)

        texts = {r["text"] for r in output}
        assert texts == {"no score", "has score"}

    def test_dedupe_preserves_all_unique_results(self) -> None:
        """Test that dedupe_results_by_text preserves all unique results."""
        results = [
            {"text": "first unique", "score": 0.9},
            {"text": "second unique", "score": 0.8},
            {"text": "third unique", "score": 0.7},
        ]

        output = dedupe_results_by_text(results)

        assert len(output) == 3
        texts = {r["text"] for r in output}
        assert texts == {"first unique", "second unique", "third unique"}
