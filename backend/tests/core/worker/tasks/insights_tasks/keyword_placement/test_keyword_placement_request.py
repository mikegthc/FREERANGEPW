"""Tests for KeywordPlacementRequest pydantic model."""

import pytest
from pydantic import ValidationError

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementRequest


@pytest.mark.unit
class TestKeywordPlacementRequestValid:
    """Tests for valid KeywordPlacementRequest creation."""

    def test_valid_request_creates_successfully(self) -> None:
        request = KeywordPlacementRequest(
            keywords=[{"id": 1, "text": "seo", "score": 0.9}],
            headings=[{"id": 1, "level": 2, "text": "Title", "position": 0}],
            focus_keyword="seo optimization",
            content="Page content here",
            language="de",
        )
        assert request.focus_keyword == "seo optimization"
        assert request.language == "de"
        assert request.keywords == [{"id": 1, "text": "seo", "score": 0.9}]
        assert request.headings == [{"id": 1, "level": 2, "text": "Title", "position": 0}]
        assert request.content == "Page content here"


@pytest.mark.unit
class TestKeywordPlacementRequestMissingFields:
    """Tests for missing required fields."""

    @pytest.mark.parametrize(
        ("missing_field", "valid_fields"),
        [
            (
                "keywords",
                {
                    "headings": [{"id": 1}],
                    "focus_keyword": "kw",
                    "content": "text",
                    "language": "de",
                },
            ),
            (
                "headings",
                {
                    "keywords": [{"id": 1}],
                    "focus_keyword": "kw",
                    "content": "text",
                    "language": "de",
                },
            ),
            (
                "focus_keyword",
                {
                    "keywords": [{"id": 1}],
                    "headings": [{"id": 1}],
                    "content": "text",
                    "language": "de",
                },
            ),
            (
                "content",
                {
                    "keywords": [{"id": 1}],
                    "headings": [{"id": 1}],
                    "focus_keyword": "kw",
                    "language": "de",
                },
            ),
            (
                "language",
                {
                    "keywords": [{"id": 1}],
                    "headings": [{"id": 1}],
                    "focus_keyword": "kw",
                    "content": "text",
                },
            ),
        ],
        ids=[
            "missing_keywords",
            "missing_headings",
            "missing_focus_keyword",
            "missing_content",
            "missing_language",
        ],
    )
    def test_missing_required_field_raises_validation_error(
        self, missing_field: str, valid_fields: dict
    ) -> None:
        with pytest.raises(ValidationError) as exc_info:
            KeywordPlacementRequest(**valid_fields)
        error_fields = [e["loc"][0] for e in exc_info.value.errors()]
        assert missing_field in error_fields
