"""Tests for KeywordPlacementAnalyzer._build_analysis_prompt method."""

import pytest

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer


@pytest.mark.unit
class TestBuildAnalysisPromptBasicStructure:
    """Tests for basic prompt structure without optional params."""

    def test_build_analysis_prompt_contains_language(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=False, language="de"
        )
        assert "de-language search" in result

    def test_build_analysis_prompt_contains_keywords(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=False
        )
        assert "versicherung vergleich" in result
        assert "101" in result

    def test_build_analysis_prompt_contains_headings(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=False
        )
        assert "h1:Versicherungen im Vergleich" in result
        assert "201" in result

    def test_build_analysis_prompt_no_context_block_without_optional_params(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=False
        )
        assert "PAGE CONTEXT:" not in result


@pytest.mark.unit
class TestBuildAnalysisPromptOptionalContext:
    """Tests for optional context parameters."""

    def test_build_analysis_prompt_with_tracked_page_url(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords,
            sample_headings,
            only_missing=False,
            tracked_page_url="https://allianz.de/versicherung",
        )
        assert "PAGE CONTEXT:" in result
        assert "Page URL: https://allianz.de/versicherung" in result

    def test_build_analysis_prompt_with_focus_keyword(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords,
            sample_headings,
            only_missing=False,
            focus_keyword="kfz versicherung",
        )
        assert "PAGE CONTEXT:" in result
        assert "Focus Keyword: kfz versicherung" in result

    def test_build_analysis_prompt_with_focus_keyword_intents(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords,
            sample_headings,
            only_missing=False,
            focus_keyword_intents="02",
        )
        assert "PAGE CONTEXT:" in result
        assert "Focus Keyword Intent (0-3):" in result

    def test_build_analysis_prompt_with_all_context_params(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords,
            sample_headings,
            only_missing=False,
            tracked_page_url="https://allianz.de/page",
            focus_keyword="versicherung",
            focus_keyword_intents="13",
            language="en",
        )
        assert "PAGE CONTEXT:" in result
        assert "Page URL: https://allianz.de/page" in result
        assert "Focus Keyword: versicherung" in result
        assert "Focus Keyword Intent (0-3):" in result
        assert "en-language search" in result


@pytest.mark.unit
class TestBuildAnalysisPromptOnlyMissingFlag:
    """Tests for only_missing parameter affecting the optional block."""

    def test_build_analysis_prompt_only_missing_false_includes_reuse_rules(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=False
        )
        assert "Re-using the same keywords" in result
        assert "Make sure every headline has at least 1 suggestion" in result

    def test_build_analysis_prompt_only_missing_true_excludes_reuse_rules(
        self,
        analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        result = analyzer._build_analysis_prompt(
            sample_keywords, sample_headings, only_missing=True
        )
        assert "Re-using the same keywords" not in result
        assert "Make sure every headline has at least 1 suggestion" not in result
