"""Tests for SemrushService.get_keyword_data() method."""

import httpx
import pytest
import respx
from sqlalchemy.sql.coercions import expect

from src.app.services.semrush_service import SemrushKeywordDataRequest, SemrushService

from .conftest import (
    SEMRUSH_API_URL,
    make_semrush_error_response,
    make_semrush_keyword_csv_response,
)


class TestGetKeywordDataSuccess:
    """Tests for successful get_keyword_data execution."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_success_returns_keyword_data(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that get_keyword_data returns parsed keyword data on success."""
        keywords = [
            {"keyword": "seo tips", "volume": 1000, "kd": 45, "intents": "0, 1"},
            {"keyword": "seo tools", "volume": 800, "kd": 50, "intents": "1"},
            {"keyword": "seo strategy", "volume": 600, "kd": 55, "intents": "0"},
        ]

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_keyword_csv_response(keywords=keywords),
            )
        )

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is None
        assert len(result.data) == 3
        assert result.data[0]["keyword"] == "seo tips"
        assert result.data[0]["volume"] == 1000
        assert result.data[0]["kd"] == 45

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_sends_phrase_these_type(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that get_keyword_data sends phrase_these type with semicolon-joined keywords."""
        route = respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
        )

        await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert route.called
        request = route.calls[0].request
        assert request.url.params["type"] == "phrase_these"
        assert request.url.params["phrase"] == "seo tips;seo tools;seo strategy"

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_handles_null_volume_and_kd(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that get_keyword_data returns None for missing volume/kd."""
        csv_data = "Keyword;Search Volume;Keyword Difficulty;Intent\nseo tips;;;"

        respx.get(SEMRUSH_API_URL).mock(return_value=httpx.Response(200, text=csv_data))

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is None
        assert result.data[0]["volume"] is None
        assert result.data[0]["kd"] is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_sets_zero_kd_to_none(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that get_keyword_data converts zero kd to None."""
        keywords = [{"keyword": "test", "volume": 100, "kd": 0, "intents": "0"}]

        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_keyword_csv_response(keywords=keywords),
            )
        )

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.data[0]["kd"] is None


class TestGetKeywordDataMockMode:
    """Tests for mock mode get_keyword_data."""

    @pytest.mark.asyncio
    async def test_get_keyword_data_mock_mode_returns_mock_data(
        self,
        mock_semrush_service: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that mock mode returns mock data without API call."""
        result = await mock_semrush_service.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is None
        assert len(result.data) == 3
        assert result.data[0]["keyword"] == "seo tips"
        assert result.data[1]["keyword"] == "seo tools"
        assert result.data[2]["keyword"] == "seo strategy"


class TestGetKeywordDataBatching:
    """Tests for get_keyword_data batching logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_batches_large_keyword_lists(
        self,
        semrush_service_real_mode: SemrushService,
    ) -> None:
        """Test that large keyword lists are split into batches."""
        # Create request with many keywords to trigger batching
        keywords = [f"keyword{i}" for i in range(150)]
        request = SemrushKeywordDataRequest(keywords=keywords, database="de")

        route = respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
        )

        await semrush_service_real_mode.get_keyword_data(request, batch_size=100)

        # Should make 2 requests for 150 keywords with batch_size=100
        assert route.call_count == 2


class TestGetKeywordDataErrorResponses:
    """Tests for get_keyword_data error responses (circuit breaker wrapped)."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_timeout_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that timeout exception returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(side_effect=httpx.TimeoutException("Request timed out"))

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is not None
        assert "Failed to get any keyword data" in result.error
        assert "Request timed out" in result.error
        assert result.data == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_connection_error_returns_error_response(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that connection error returns error response (wrapped by circuit breaker)."""
        respx.get(SEMRUSH_API_URL).mock(side_effect=httpx.ConnectError("Connection refused"))

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is not None
        assert "Failed to get any keyword data" in result.error
        assert result.data == []


class TestGetKeywordDataErrorHandling:
    """Tests for get_keyword_data error handling."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_nothing_found_returns_null_data(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that NOTHING FOUND error returns keywords with null values."""
        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(
                200,
                text=make_semrush_error_response(error_code=50, error_message="NOTHING FOUND"),
            )
        )

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is None
        assert len(result.data) == 3
        # All values should be None for NOTHING FOUND
        for item in result.data:
            assert item["volume"] is None
            assert item["kd"] is None
            assert item["intents"] is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_empty_response_returns_error(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that empty response returns error."""
        respx.get(SEMRUSH_API_URL).mock(return_value=httpx.Response(200, text=""))

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is not None
        assert "Failed to get any keyword data" in result.error
        assert result.data == []

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_api_error_continues_with_next_batch(
        self,
        semrush_service_real_mode: SemrushService,
    ) -> None:
        """Test that API error in one batch doesn't stop processing of other batches."""
        keywords = [f"keyword{i}" for i in range(5)]
        request = SemrushKeywordDataRequest(keywords=keywords, database="de")
        expected_data = [
            {"keyword": "test keyword 1", "volume": 100, "kd": 11, "intents": "01"},
            {"keyword": "test keyword 2", "volume": 200, "kd": 12, "intents": "01"},
        ]

        # Return error for first call, success for second
        call_count = 0

        def mock_response(request: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return httpx.Response(
                    200,
                    text=make_semrush_error_response(error_code=120, error_message="Rate limit"),
                )
            return httpx.Response(200, text=make_semrush_keyword_csv_response(num_results=2))

        respx.get(SEMRUSH_API_URL).mock(side_effect=mock_response)

        result = await semrush_service_real_mode.get_keyword_data(request, batch_size=3)

        # Should have partial results from second batch
        assert len(result.data) == 2
        assert result.data == expected_data

    @pytest.mark.asyncio
    @respx.mock
    async def test_get_keyword_data_http_error_continues_processing(
        self,
        semrush_service_real_mode: SemrushService,
        sample_semrush_keyword_data_request: SemrushKeywordDataRequest,
    ) -> None:
        """Test that HTTP error returns error in result."""
        respx.get(SEMRUSH_API_URL).mock(return_value=httpx.Response(500, text="Internal Server Error"))

        result = await semrush_service_real_mode.get_keyword_data(sample_semrush_keyword_data_request)

        assert result.error is not None
        assert "Failed to get any keyword data" in result.error
        assert result.data == []
