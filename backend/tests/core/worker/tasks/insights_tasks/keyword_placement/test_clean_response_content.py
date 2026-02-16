"""Tests for KeywordPlacementAnalyzer._clean_response_content method.

Note: This function uses a one-line-skip approach. After encountering a ``` line,
only the NEXT line is skipped, then the flag resets. It does NOT remove all content
between ``` fences.
"""

import pytest

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer


@pytest.mark.unit
class TestCleanResponseContentNoMarkdown:
    """Tests where content has no markdown markers."""

    def test_clean_response_content_plain_text_returns_unchanged(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        content = "1; 10, 20\n2; 30, 40"
        result = analyzer._clean_response_content(content)
        assert result == "1; 10, 20\n2; 30, 40"

    def test_clean_response_content_empty_string_returns_empty(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        result = analyzer._clean_response_content("")
        assert result == ""


@pytest.mark.unit
class TestCleanResponseContentWithMarkdown:
    """Tests where content contains markdown code block markers."""

    def test_clean_response_content_removes_triple_backtick_and_skips_next_line(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        # ``` -> skip_current_line=True, continue
        # "1; 10, 20" -> skipped (skip=True), skip set to False
        # "2; 30, 40" -> kept
        # ``` -> skip_current_line=True, continue
        content = "```\n1; 10, 20\n2; 30, 40\n```"
        result = analyzer._clean_response_content(content)
        assert result == "2; 30, 40"

    def test_clean_response_content_removes_language_specific_block(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        # ```python -> skip=True, continue
        # "1; 10, 20" -> skipped, skip=False
        # "2; 30, 40" -> kept
        # ``` -> skip=True, continue
        content = "```python\n1; 10, 20\n2; 30, 40\n```"
        result = analyzer._clean_response_content(content)
        assert result == "2; 30, 40"

    def test_clean_response_content_removes_json_block(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        content = "```json\ndata here\nmore data\n```"
        result = analyzer._clean_response_content(content)
        assert result == "more data"

    def test_clean_response_content_multiple_code_blocks(
        self, analyzer: KeywordPlacementAnalyzer
    ) -> None:
        # "before" -> kept (skip=False)
        # "```" -> skip=True, continue
        # "first block line1" -> skipped, skip=False
        # "first block line2" -> kept
        # "```" -> skip=True, continue
        # "between" -> skipped, skip=False
        # "```" -> skip=True, continue
        # "second block" -> skipped, skip=False
        # "```" -> skip=True, continue
        content = "before\n```\nfirst block line1\nfirst block line2\n```\nbetween\n```\nsecond block\n```"
        result = analyzer._clean_response_content(content)
        assert result == "before\nfirst block line2"
