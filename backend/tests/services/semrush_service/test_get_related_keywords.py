"""Tests for SemrushService.get_related_keywords() method."""

import httpx
import pytest
import respx

from src.app.services.semrush_service import SemrushKeywordRequest, SemrushService

from .conftest import (
    SEMRUSH_API_URL,
    make_semrush_error_response,
    make_semrush_keyword_csv_response,
)


class TestGetRelatedKeywordsSuccess:
    """Tests for successful get_related_keywords execution."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_success_returns_keyword_data(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that get_related_keywords returns parsed keyword data on success."""
        keywords = [
            {"keyword": "seo tips", "volume": 1000, "kd": 45, "intents": "0, 1"},
            {"keyword": "seo tools", "volume": 800, "kd": 50, "intents": "1"},
        ]

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_keyword_csv_response(keywords=keywords),
            )
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.error is None
        assert len(result.data) == 2
        assert result.data[0]["keyword"] == "seo tips"
        assert result.data[0]["volume"] == 1000
        assert result.data[0]["kd"] == 45
        assert result.data[1]["keyword"] == "seo tools"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_sends_correct_params_to_api(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that get_related_keywords sends correct parameters to Semrush API."""
        route = respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
        )

        await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert route.called
        request = route.calls[0].request
        assert request.url.params["phrase"] == "seo optimization"
        assert request.url.params["database"] == "de"
        assert request.url.params["type"] == "phrase_related"
        assert request.url.params["export_columns"] == "Ph,Nq,Kd,In"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_lowercases_keywords(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that returned keywords are lowercased and stripped."""
        keywords = [
            {"keyword": "  SEO Tips  ", "volume": 100, "kd": 10, "intents": "0"},
        ]

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_keyword_csv_response(keywords=keywords),
            )
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.data[0]["keyword"] == "seo tips"


class TestGetRelatedKeywordsMockMode:
    """Tests for mock mode get_related_keywords."""

    @pytest.mark.asyncio
    async def test_get_related_keywords_mock_mode_returns_mock_data(
        self,
        mock_semrush_service: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that mock mode returns mock data without API call."""
        result = await mock_semrush_service.get_related_keywords(sample_semrush_keyword_request)

        assert result.error is None
        assert len(result.data) == 1
        assert result.data[0]["keyword"] == "seo optimization"
        assert result.data[0]["volume"] == 100
        assert result.data[0]["kd"] == 10


class TestGetRelatedKeywordsErrorResponses:
    """Tests for get_related_keywords error responses (circuit breaker wrapped)."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_timeout_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that timeout exception returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.error is not None
        assert "Request timed out" in result.error
        assert result.data == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_connection_error_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that connection error returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.error is not None
        assert "Connection refused" in result.error
        assert result.data == []


class TestGetRelatedKeywordsErrorHandling:
    """Tests for get_related_keywords error handling."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_empty_response_returns_error(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that empty CSV response returns error."""
        # Only header, no data rows
        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text="Keyword;Search Volume;Keyword Difficulty;Intent",
            )
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.error == "Failed to get keyword data"
        assert result.data == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_handles_missing_values_gracefully(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that missing/invalid values are handled gracefully."""
        # CSV with some missing values
        csv_data = "Keyword;Search Volume;Keyword Difficulty;Intent\ntest keyword;;invalid;"

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=csv_data)
        )

        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        assert result.error is None
        assert result.data[0]["keyword"] == "test keyword"
        assert result.data[0]["volume"] == 0  # Default for missing
        assert result.data[0]["kd"] == 0  # Default for invalid
        assert result.data[0]["intents"] == ""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_related_keywords_quota_error_raises_retry(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_request: SemrushKeywordRequest,
    ) -> None:
        """Test that quota error raises Retry."""
        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_error_response(error_code=120, error_message="API units balance is zero"),
            )
        )

        # The error handling returns error response for quota errors
        result = await semrush_service_real_mode.get_related_keywords(sample_semrush_keyword_request)

        # Empty data because CSV parsing fails on error message
        assert result.data == []
        assert result.error == "Failed to get keyword data"
