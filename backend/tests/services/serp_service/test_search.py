"""Tests for SerpService.search() method."""

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.serp_service import SerpApiRequest, SerpService

from .conftest import (
    SERPAPI_BASE_URL,
    make_serp_error_response,
    make_serp_search_response,
)


class TestSearchSuccess:
    """Tests for successful search execution."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_success_returns_organic_results(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that search returns organic results on success."""
        expected_results = [
            {"position": 1, "title": "First Result", "link": "https://example1.com"},
            {"position": 2, "title": "Second Result", "link": "https://example2.com"},
        ]

        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_search_response(organic_results=expected_results),
            )
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.organic_results == expected_results
        assert result.error is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_sends_correct_params_to_api(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that search sends correct parameters to SerpAPI."""
        route = respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(200, json=make_serp_search_response())
        )

        await serp_service_real_mode.search(sample_serp_request)

        assert route.called
        request = route.calls[0].request
        assert request.url.params["q"] == "test seo query"
        assert request.url.params["gl"] == "DE"
        assert request.url.params["hl"] == "de"
        assert request.url.params["location"] == "Germany"
        assert request.url.params["google_domain"] == "google.de"
        assert request.url.params["engine"] == "google_light"
        assert request.url.params["num"] == "10"
        assert request.url.params["start"] == "0"
        assert request.url.params["no_cache"] == "true"

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_with_dict_params_works(
        self,
        serp_service_real_mode: SerpService,
    ) -> None:
        """Test that search works with dict parameters directly."""
        expected_results = [{"position": 1, "title": "Dict Result", "link": "https://example.com"}]

        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_search_response(organic_results=expected_results),
            )
        )

        dict_params = {
            "q": "test query",
            "gl": "US",
            "hl": "en",
            "api_key": "test-key",
            "engine": "google_light",
            "num": 5,
            "start": 0,
        }

        result = await serp_service_real_mode.search(dict_params)

        assert result.organic_results == expected_results
        assert result.error is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_stores_raw_data_in_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that search stores the raw API response."""
        response_data = make_serp_search_response()

        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(200, json=response_data)
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.raw_data == response_data


class TestSearchMockMode:
    """Tests for mock mode search."""

    @pytest.mark.asyncio
    async def test_search_mock_mode_returns_mock_data(
        self,
        mock_serp_service: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that mock mode returns mock data without API call."""
        result = await mock_serp_service.search(sample_serp_request)

        assert result.error is None
        assert result.raw_data is not None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("num_results", [3, 5, 7])
    async def test_search_mock_mode_limits_results_by_num_results(
        self,
        num_results: int,
    ) -> None:
        """Test that mock mode respects num_results parameter."""
        service = SerpService(mock=True)
        request = SerpApiRequest(
            query="test query",
            gl="DE",
            hl="de",
            location="Germany",
            google_domain="google.de",
            num_results=num_results,
        )

        result = await service.search(request)

        assert len(result.organic_results) <= num_results


class TestSearchRetryLogic:
    """Tests for search retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_rate_limit_429_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that 429 rate limit response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(429, json={"error": "Rate limit exceeded"})
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.search(sample_serp_request)

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_service_unavailable_503_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that 503 service unavailable response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(503, json={"error": "Service unavailable"})
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.search(sample_serp_request)

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_timeout_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that timeout exception returns error response (wrapped by circuit breaker)."""
        respx.get(SERPAPI_BASE_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.error is not None
        assert "Request timed out" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_connection_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that connection error returns error response (wrapped by circuit breaker)."""
        respx.get(SERPAPI_BASE_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.error is not None
        assert "Connection refused" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_quota_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that quota error returns response with error field."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_error_response("You have exceeded your quota limit"),
            )
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.error == "SERPAPI error: You have exceeded your quota limit"


class TestSearchErrorHandling:
    """Tests for search error handling."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_api_error_raises_retry(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that API error in JSON response raises Retry."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_error_response("Invalid API key"),
            )
        )

        with pytest.raises(Retry):
            await serp_service_real_mode.search(sample_serp_request)

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_no_organic_results_returns_empty_list(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that empty organic results returns empty list."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_serp_search_response(organic_results=[]),
            )
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.organic_results == []
        assert result.error is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_search_http_error_returns_error_response(
        self,
        serp_service_real_mode: SerpService,
        sample_serp_request: SerpApiRequest,
    ) -> None:
        """Test that non-retryable HTTP error returns error response."""
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(400, json={"error": "Bad request"})
        )

        result = await serp_service_real_mode.search(sample_serp_request)

        assert result.error is not None
        assert "400" in result.error
