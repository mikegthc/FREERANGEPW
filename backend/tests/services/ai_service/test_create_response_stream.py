"""Tests for AIService.create_response_stream() method."""

import json

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import AIService

from .conftest import (
    OPENAI_RESPONSES_URL,
    make_openai_error_response,
)


def make_response_api_response(
    response_id: str = "resp_test_123",
    model: str = "gpt-4o",
    content: str = "Test response content",
) -> dict:
    """Create an OpenAI responses API response dict."""
    return {
        "id": response_id,
        "object": "response",
        "created_at": 1234567890,
        "model": model,
        "output": [
            {
                "type": "message",
                "id": "msg_123",
                "status": "completed",
                "role": "assistant",
                "content": [
                    {
                        "type": "output_text",
                        "text": content,
                    }
                ],
            }
        ],
        "status": "completed",
    }


class TestCreateResponseStreamSuccess:
    """Tests for successful streaming response creation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_sends_correct_request_parameters(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response_stream sends correct request parameters."""
        route = respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(200, json=make_response_api_response())
        )

        await ai_service_real_mode.create_response_stream(
            input="Hello, how are you?",
        )

        assert route.called
        request_data = json.loads(route.calls[0].request.content)
        assert request_data["input"] == "Hello, how are you?"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_with_instructions_sends_instructions_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response_stream sends instructions parameter in request."""
        route = respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(200, json=make_response_api_response())
        )

        await ai_service_real_mode.create_response_stream(
            input="Hello",
            instructions="Be helpful and concise",
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["instructions"] == "Be helpful and concise"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_with_previous_response_id_sends_id_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response_stream sends previous_response_id in request."""
        route = respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(200, json=make_response_api_response())
        )

        await ai_service_real_mode.create_response_stream(
            input="Continue",
            previous_response_id="resp_abc123",
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["previous_response_id"] == "resp_abc123"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_with_store_true_sends_store_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response_stream sends store parameter in request."""
        route = respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(200, json=make_response_api_response())
        )

        await ai_service_real_mode.create_response_stream(
            input="Hello",
            store=True,
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["store"] is True

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_sends_model_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response_stream sends model parameter in request."""
        route = respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(200, json=make_response_api_response())
        )

        await ai_service_real_mode.create_response_stream(
            input="Hello",
            model="gpt-4o-mini",
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["model"] == "gpt-4o-mini"


class TestCreateResponseStreamRetryLogic:
    """Tests for streaming response retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_rate_limit_error_raises_retry_with_delay_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that rate limit error raises Retry with defer=5."""
        respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(
                429,
                json=make_openai_error_response(
                    error_type="rate_limit_error",
                    message="Rate limit exceeded",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response_stream(input="Hello")

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_timeout_exception_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that timeout exception raises Retry with defer=10."""
        respx.post(OPENAI_RESPONSES_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response_stream(input="Hello")

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_connection_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that connection error raises Retry with defer=7.5."""
        respx.post(OPENAI_RESPONSES_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response_stream(input="Hello")

        assert exc_info.value.defer_score == 7500

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_capacity_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that capacity error raises Retry with defer=7.5."""
        respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(
                503,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Server at capacity",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response_stream(input="Hello")

        assert exc_info.value.defer_score == 7500

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_stream_server_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that server error raises Retry with defer=7.5."""
        respx.post(OPENAI_RESPONSES_URL).mock(
            return_value=httpx.Response(
                500,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Server overloaded",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response_stream(input="Hello")

        assert exc_info.value.defer_score == 7500
