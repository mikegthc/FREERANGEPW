"""Tests for SerpService.get_google_autocomplete_suggestions() method."""

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.serp_service import SerpApiKeywordRequest, SerpService

from .conftest import (
    SERPAPI_BASE_URL,
    make_serp_autocomplete_response,
    make_serp_error_response,
)


class TestAutocompleteSuccess:
    """Tests for successful autocomplete execution."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_success_returns_keywords(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that autocomplete returns keywords on success."""
        expected_keywords = ["seo tips", "seo tools", "seo strategy"]

        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_autocomplete_response(keywords=expected_keywords),
            )
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.keywords == expected_keywords
        assert result.error is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_sends_correct_params_to_api(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that autocomplete sends correct parameters to SerpAPI."""
        route = respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(200, json=make_serp_autocomplete_response())
        )

        await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert route.called
        request = route.calls[0].request
        assert request.url.params["q"] == "test keyword"
        assert request.url.params["gl"] == "DE"
        assert request.url.params["hl"] == "de"
        assert request.url.params["google_domain"] == "google.de"
        assert request.url.params["engine"] == "google_autocomplete"

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_empty_suggestions_returns_empty_list(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that empty suggestions returns empty list."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_autocomplete_response(keywords=[]),
            )
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.keywords == []
        assert result.error is None


class TestAutocompleteMockMode:
    """Tests for mock mode autocomplete."""

    @pytest.mark.asyncio
    async def test_autocomplete_mock_mode_returns_mock_keywords(
        self,
        mock_serp_service: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that mock mode returns mock keywords without API call."""
        result = await mock_serp_service.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.keywords == ["mock_keyword1", "mock_keyword2", "mock_keyword3"]
        assert result.error is None


class TestAutocompleteRetryLogic:
    """Tests for autocomplete retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_rate_limit_429_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that 429 rate limit response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(429, json={"error": "Rate limit exceeded"})
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.get_google_autocomplete_suggestions(
                sample_serp_keyword_request
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_timeout_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that timeout exception returns error response (wrapped by circuit breaker)."""
        respx.get(SERPAPI_BASE_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.error is not None
        assert "Request timed out" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_service_unavailable_503_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that 503 service unavailable response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(503, json={"error": "Service unavailable"})
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.get_google_autocomplete_suggestions(
                sample_serp_keyword_request
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_connection_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that connection error returns error response (wrapped by circuit breaker)."""
        respx.get(SERPAPI_BASE_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.error is not None
        assert "Connection refused" in result.error


class TestAutocompleteErrorHandling:
    """Tests for autocomplete error handling."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_api_error_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that API error in JSON response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_error_response("Invalid API key"),
            )
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.get_google_autocomplete_suggestions(
                sample_serp_keyword_request
            )

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_quota_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that quota error returns response with error field."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_error_response("You have exceeded your quota limit"),
            )
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.error == "SERPAPI error: You have exceeded your quota limit"

    @pytest.mark.asyncio
    @respx.mock
    async def test_autocomplete_http_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_keyword_request: SerpApiKeywordRequest,
    ) -> None:
        """Test that non-retryable HTTP error returns error response."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(400, json={"error": "Bad request"})
        )

        result = await serp_service_real_mode.get_google_autocomplete_suggestions(
            sample_serp_keyword_request
        )

        assert result.error is not None
        assert "400" in result.error
