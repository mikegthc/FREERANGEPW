"""Tests for AIService.create_chat_completion() method."""

import json

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import AIService

from .conftest import (
    OPENAI_CHAT_COMPLETIONS_URL,
    make_chat_completion_response,
    make_openai_error_response,
)


class TestCreateChatCompletionSuccess:
    """Tests for successful chat completion creation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_success_returns_chat_completion(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion returns ChatCompletion on success."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(
                    content="Test response content",
                    model="gpt-4o",
                    completion_id="chatcmpl-test-123",
                ),
            )
        )

        result = await ai_service_real_mode.create_chat_completion(messages)

        assert result.id == "chatcmpl-test-123"
        assert result.model == "gpt-4o"
        assert result.choices[0].message.content == "Test response content"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_with_custom_model_sends_model_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion sends the specified model in request."""
        messages = [{"role": "user", "content": "Hello"}]

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_chat_completion(
            messages,
            model="gpt-3.5-turbo",
        )

        assert route.called
        request_data = json.loads(route.calls[0].request.content)
        assert request_data["model"] == "gpt-3.5-turbo"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_with_custom_temperature_sends_temperature_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion sends the specified temperature."""
        messages = [{"role": "user", "content": "Hello"}]

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_chat_completion(
            messages,
            temperature=0.5,
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["temperature"] == 0.5

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_with_max_tokens_sends_max_tokens_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion sends max_tokens when specified."""
        messages = [{"role": "user", "content": "Hello"}]

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_chat_completion(
            messages,
            max_tokens=100,
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["max_tokens"] == 100

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_sends_messages_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion sends the messages in request."""
        messages = [
            {"role": "system", "content": "You are helpful."},
            {"role": "user", "content": "Hello"},
        ]

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_chat_completion(messages)

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["messages"] == messages

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_sends_authorization_header(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_chat_completion sends correct authorization header."""
        messages = [{"role": "user", "content": "Hello"}]

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_chat_completion(messages)

        request = route.calls[0].request
        assert request.headers["Authorization"] == "Bearer test-api-key"


class TestCreateChatCompletionMockMode:
    """Tests for mock mode chat completion."""

    @pytest.mark.asyncio
    async def test_create_chat_completion_mock_mode_returns_mock_chat_completion(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock mode returns mock ChatCompletion without API call."""
        messages = [{"role": "user", "content": "Hello"}]

        result = await ai_service_mock_mode.create_chat_completion(messages)

        assert result.id == "mock_response"
        assert result.object == "chat.completion"

    @pytest.mark.asyncio
    async def test_create_chat_completion_mock_response_has_expected_structure(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock response has expected structure."""
        messages = [{"role": "user", "content": "Hello"}]

        result = await ai_service_mock_mode.create_chat_completion(messages)

        assert result.created == 1234567890
        assert result.choices[0].finish_reason == "stop"
        assert result.choices[0].index == 0

    @pytest.mark.asyncio
    async def test_create_chat_completion_mock_response_id_is_mock_response(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock response id is 'mock_response'."""
        messages = [{"role": "user", "content": "Hello"}]

        result = await ai_service_mock_mode.create_chat_completion(messages)

        assert result.id == "mock_response"

    @pytest.mark.asyncio
    async def test_create_chat_completion_mock_response_content_is_mock_response(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock response content is 'Mock response'."""
        messages = [{"role": "user", "content": "Hello"}]

        result = await ai_service_mock_mode.create_chat_completion(messages)

        assert result.choices[0].message.content == "Mock response"
        assert result.choices[0].message.role == "assistant"
        assert result.usage is not None
        assert result.usage.prompt_tokens == 5
        assert result.usage.completion_tokens == 10
        assert result.usage.total_tokens == 15


class TestCreateChatCompletionRetryLogic:
    """Tests for chat completion retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_rate_limit_429_raises_retry_with_delay_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that 429 rate limit response raises Retry with defer=5."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                429,
                json=make_openai_error_response(
                    error_type="rate_limit_error",
                    message="Rate limit exceeded",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_chat_completion(messages)

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_quota_error_raises_retry_with_delay_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that quota error raises Retry with defer=5."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                429,
                json=make_openai_error_response(
                    error_type="insufficient_quota",
                    message="You exceeded your current quota",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_chat_completion(messages)

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_timeout_exception_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that timeout exception raises Retry with defer=10."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_chat_completion(messages)

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_chat_completion_connect_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that connection error raises Retry with defer=7.5."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_chat_completion(messages)

        assert exc_info.value.defer_score == 7500

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "status_code",
        [500, 502, 503],
    )
    async def test_create_chat_completion_server_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
        status_code: int,
    ) -> None:
        """Test that server errors raise Retry with defer=7.5."""
        messages = [{"role": "user", "content": "Hello"}]

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                status_code,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Server error",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_chat_completion(messages)

        assert exc_info.value.defer_score == 7500
