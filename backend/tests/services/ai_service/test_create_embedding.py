"""Tests for AIService.create_embedding() method."""

import json

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import AIService

from .conftest import (
    OPENAI_EMBEDDINGS_URL,
    make_embedding_response,
    make_openai_error_response,
)


class TestCreateEmbeddingSuccess:
    """Tests for successful embedding creation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_single_text_returns_embedding_response(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_embedding with single text returns embedding response."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(200, json=make_embedding_response())
        )

        result = await ai_service_real_mode.create_embedding("test text")

        assert result.model == "text-embedding-3-small"
        assert result.data[0].index == 0
        assert result.data[0].embedding == [0.1] * 1536

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_multiple_texts_returns_embedding_response(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_embedding with multiple texts returns embedding response."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(200, json=make_embedding_response())
        )

        result = await ai_service_real_mode.create_embedding(["text1", "text2"])

        assert result.model == "text-embedding-3-small"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_with_custom_model_sends_model_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_embedding sends the specified model in request."""
        route = respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                200, json=make_embedding_response(model="text-embedding-ada-002")
            )
        )

        await ai_service_real_mode.create_embedding(
            "test text",
            model="text-embedding-ada-002",
        )

        assert route.called
        request_data = json.loads(route.calls[0].request.content)
        assert request_data["model"] == "text-embedding-ada-002"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_sends_input_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_embedding sends the input text in request."""
        route = respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(200, json=make_embedding_response())
        )

        await ai_service_real_mode.create_embedding("test text for embedding")

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["input"] == "test text for embedding"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_sends_authorization_header(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_embedding sends correct authorization header."""
        route = respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(200, json=make_embedding_response())
        )

        await ai_service_real_mode.create_embedding("test text")

        request = route.calls[0].request
        assert request.headers["Authorization"] == "Bearer test-api-key"


class TestCreateEmbeddingMockMode:
    """Tests for mock mode embedding creation."""

    @pytest.mark.asyncio
    async def test_create_embedding_mock_mode_returns_mock_embedding(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock mode returns mock embedding without API call."""
        result = await ai_service_mock_mode.create_embedding("test text")

        assert result.model == "text-embedding-3-small"
        assert result.object == "list"

    @pytest.mark.asyncio
    async def test_create_embedding_mock_response_has_1536_dimensions(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock embedding has 1536 dimensions."""
        result = await ai_service_mock_mode.create_embedding("test text")

        embedding = result.data[0].embedding
        assert len(embedding) == 1536

    @pytest.mark.asyncio
    async def test_create_embedding_mock_response_values_in_range(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock embedding values are in [-1, 1] range."""
        result = await ai_service_mock_mode.create_embedding("test text")

        embedding = result.data[0].embedding
        for value in embedding:
            assert -1 <= value <= 1

    @pytest.mark.asyncio
    async def test_create_embedding_mock_response_structure(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock response has correct structure."""
        result = await ai_service_mock_mode.create_embedding("test text")

        assert result.data[0].index == 0
        assert result.data[0].object == "embedding"
        assert result.usage.prompt_tokens == 5
        assert result.usage.total_tokens == 10


class TestCreateEmbeddingRetryLogic:
    """Tests for embedding creation retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_rate_limit_error_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that rate limit error raises Retry with defer=10."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                429,
                json=make_openai_error_response(
                    error_type="rate_limit_error",
                    message="Rate limit exceeded",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_embedding("test text")

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_quota_error_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that quota error raises Retry with defer=10."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                429,
                json=make_openai_error_response(
                    error_type="insufficient_quota",
                    message="You exceeded your current quota",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_embedding("test text")

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_timeout_error_in_message_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that error with 'timeout' in message raises Retry with defer=10."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                500,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Request timeout while processing",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_embedding("test text")

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_capacity_error_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that capacity error raises Retry with defer=10."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            return_value=httpx.Response(
                503,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Server at capacity, please retry",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_embedding("test text")

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_timeout_exception_raises_circuit_breaker_error(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that httpx TimeoutException raises circuit breaker error.

        Note: The actual httpx timeout error message contains 'timed out' not 'timeout',
        which doesn't match the retry logic check, so it propagates as an exception.
        """
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        with pytest.raises(Exception, match="Error in circuit"):
            await ai_service_real_mode.create_embedding("test text")

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_embedding_connection_error_raises_circuit_breaker_error(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that httpx ConnectError raises circuit breaker error."""
        respx.post(OPENAI_EMBEDDINGS_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        with pytest.raises(Exception, match="Error in circuit"):
            await ai_service_real_mode.create_embedding("test text")
