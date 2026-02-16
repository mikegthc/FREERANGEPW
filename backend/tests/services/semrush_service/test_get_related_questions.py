"""Tests for SemrushService.get_related_questions() method."""

import httpx
import pytest
import respx

from src.app.services.semrush_service import SemrushKeywordRequest, SemrushService

from .conftest import (
    SEMRUSH_API_URL,
    make_semrush_keyword_csv_response,
)


class TestGetRelatedQuestionsSuccess:
    """Tests for successful get_related_questions execution."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_questions_success_returns_questions(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that get_related_questions returns parsed question data on success."""
        keywords = [
            {"keyword": "what is seo", "volume": 5000, "kd": 30, "intents": "0"},
            {"keyword": "how to do seo", "volume": 3000, "kd": 35, "intents": "0, 1"},
        ]

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_keyword_csv_response(keywords=keywords),
            )
        )

        result = await semrush_service_real_mode.get_related_questions(sample_semrush_keyword_request)

        assert result.error is None
        assert len(result.data) == 2
        assert result.data[0]["keyword"] == "what is seo"
        assert result.data[0]["volume"] == 5000
        assert result.data[1]["keyword"] == "how to do seo"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_questions_sends_phrase_questions_type(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that get_related_questions sends phrase_questions type to API."""
        route = respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
        )

        await semrush_service_real_mode.get_related_questions(sample_semrush_keyword_request)

        assert route.called
        request = route.calls[0].request
        assert request.url.params["type"] == "phrase_questions"


class TestGetRelatedQuestionsMockMode:
    """Tests for mock mode get_related_questions."""

    @pytest.mark.asyncio
    async def test_get_related_questions_mock_mode_returns_mock_data(
        self,
        mock_semrush_service: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that mock mode returns mock data without API call."""
        result = await mock_semrush_service.get_related_questions(sample_semrush_keyword_request)

        assert result.error is None
        assert len(result.data) == 1
        assert result.data[0]["keyword"] == "seo optimization"


class TestGetRelatedQuestionsErrorResponses:
    """Tests for get_related_questions error responses (circuit breaker wrapped)."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_questions_timeout_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that timeout exception returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        result = await semrush_service_real_mode.get_related_questions(sample_semrush_keyword_request)

        assert result.error is not None
        assert "Request timed out" in result.error
        assert result.data == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_questions_connection_error_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that connection error returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        result = await semrush_service_real_mode.get_related_questions(sample_semrush_keyword_request)

        assert result.error is not None
        assert "Connection refused" in result.error
        assert result.data == []


class TestGetRelatedQuestionsErrorHandling:
    """Tests for get_related_questions error handling."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_questions_empty_response_returns_error(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that empty CSV response returns error."""
        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text="Keyword;Search Volume;Keyword Difficulty;Intent",
            )
        )

        result = await semrush_service_real_mode.get_related_questions(sample_semrush_keyword_request)

        assert result.error == "Failed to get keyword data"
        assert result.data == []
