"""Tests for KeywordPlacementAnalyzer.analyze_keyword_placements method."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.core.config import settings
from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.keyword_placement"


def _make_mock_response(content: str) -> MagicMock:
    """Build a mock ChatCompletion-like response object."""
    response = MagicMock()
    response.choices = [MagicMock()]
    response.choices[0].message.content = content
    return response


@pytest.fixture
def mock_analyzer() -> KeywordPlacementAnalyzer:
    """Create analyzer with fully controllable mock AIService."""
    with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
        mock_ai = MagicMock()
        mock_ai.client = MagicMock()  # non-None so no ValueError
        mock_ai_cls.return_value = mock_ai
        inst = KeywordPlacementAnalyzer()
    return inst


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnalyzeKeywordPlacementsEarlyReturn:
    """Tests for early return on empty inputs."""

    async def test_empty_keywords_returns_empty_list(
        self, mock_analyzer: KeywordPlacementAnalyzer
    ) -> None:
        result = await mock_analyzer.analyze_keyword_placements(
            keywords=[], headings=[("h1:Title", 1)]
        )
        assert result == []

    async def test_empty_headings_returns_empty_list(
        self, mock_analyzer: KeywordPlacementAnalyzer
    ) -> None:
        result = await mock_analyzer.analyze_keyword_placements(
            keywords=[("kw", 1)], headings=[]
        )
        assert result == []


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnalyzeKeywordPlacementsSuccessfulCall:
    """Tests for successful primary API call path."""

    async def test_primary_api_call_returns_parsed_result(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_response = _make_mock_response("201; 101, 102\n202; 103")
        mock_analyzer.ai_service.create_response = AsyncMock(return_value=mock_response)

        result = await mock_analyzer.analyze_keyword_placements(
            keywords=sample_keywords, headings=sample_headings
        )

        assert result == [
            {"headline_id": 201, "suggestions": [101, 102]},
            {"headline_id": 202, "suggestions": [103]},
        ]

    async def test_primary_api_call_uses_correct_parameters(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_response = _make_mock_response("201; 101")
        mock_analyzer.ai_service.create_response = AsyncMock(return_value=mock_response)

        await mock_analyzer.analyze_keyword_placements(
            keywords=sample_keywords, headings=sample_headings
        )

        call_kwargs = mock_analyzer.ai_service.create_response.call_args.kwargs
        assert call_kwargs["model"] == settings.OPENAI_MODEL_FOR_PLACEMENT
        assert call_kwargs["temperature"] == 0.1
        assert call_kwargs["max_output_tokens"] == 10000
        assert call_kwargs["use_extraction_circuit"] is True


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnalyzeKeywordPlacementsFallback:
    """Tests for fallback to create_chat_completion when primary fails."""

    async def test_primary_fails_fallback_succeeds(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_fallback_response = _make_mock_response("201; 101")
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            return_value=mock_fallback_response
        )

        result = await mock_analyzer.analyze_keyword_placements(
            keywords=sample_keywords, headings=sample_headings
        )

        assert result == [{"headline_id": 201, "suggestions": [101]}]
        mock_analyzer.ai_service.create_chat_completion.assert_called_once()

    async def test_fallback_uses_correct_parameters(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_fallback_response = _make_mock_response("201; 101")
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            return_value=mock_fallback_response
        )

        await mock_analyzer.analyze_keyword_placements(
            keywords=sample_keywords, headings=sample_headings
        )

        call_kwargs = mock_analyzer.ai_service.create_chat_completion.call_args.kwargs
        assert call_kwargs["model"] == settings.OPENAI_MODEL
        assert call_kwargs["temperature"] == 0.1
        assert call_kwargs["max_tokens"] == 4096
        assert call_kwargs["use_extraction_circuit"] is True

    async def test_both_api_calls_fail_raises_runtime_error(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            side_effect=Exception("Fallback also failed")
        )

        with pytest.raises(RuntimeError, match="Failed to analyze keyword placements"):
            await mock_analyzer.analyze_keyword_placements(
                keywords=sample_keywords, headings=sample_headings
            )


@pytest.mark.unit
@pytest.mark.asyncio
class TestAnalyzeKeywordPlacementsErrorHandling:
    """Tests for specific error types."""

    async def test_no_client_raises_runtime_error(
        self,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
            mock_ai = MagicMock()
            mock_ai.client = None
            mock_ai_cls.return_value = mock_ai
            analyzer = KeywordPlacementAnalyzer()

        with pytest.raises(RuntimeError, match="Failed to analyze keyword placements"):
            await analyzer.analyze_keyword_placements(
                keywords=sample_keywords, headings=sample_headings
            )

    async def test_timeout_error_from_fallback_raises_timeout_error(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        # Primary fails with generic exception -> inner except catches, triggers fallback
        # Fallback raises TimeoutError -> escapes inner try -> outer except TimeoutError catches
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            side_effect=TimeoutError("timed out")
        )

        with pytest.raises(TimeoutError, match="OpenAI API timeout"):
            await mock_analyzer.analyze_keyword_placements(
                keywords=sample_keywords, headings=sample_headings
            )

    async def test_circuit_breaker_error_raises_service_unavailable(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            side_effect=RuntimeError("CircuitBreakerError: service down")
        )

        with pytest.raises(RuntimeError, match="OpenAI service unavailable"):
            await mock_analyzer.analyze_keyword_placements(
                keywords=sample_keywords, headings=sample_headings
            )

    async def test_rate_limit_error_raises_rate_limit_message(
        self,
        mock_analyzer: KeywordPlacementAnalyzer,
        sample_keywords: list[tuple[str, int]],
        sample_headings: list[tuple[str, int]],
    ) -> None:
        mock_analyzer.ai_service.create_response = AsyncMock(
            side_effect=Exception("Primary failed")
        )
        mock_analyzer.ai_service.create_chat_completion = AsyncMock(
            side_effect=Exception("Rate limit exceeded for model")
        )

        with pytest.raises(RuntimeError, match="OpenAI rate limit exceeded"):
            await mock_analyzer.analyze_keyword_placements(
                keywords=sample_keywords, headings=sample_headings
            )
