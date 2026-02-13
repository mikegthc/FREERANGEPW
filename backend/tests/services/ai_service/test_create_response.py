"""Tests for AIService.create_response() method."""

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


class TestCreateResponseSuccess:
    """Tests for successful response creation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_success_returns_chat_completion(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response returns ChatCompletion on success."""
        system_prompt = "You are a helpful assistant."
        expected_output = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "index": 0,
                    "logprobs": None,
                    "message": {
                        "annotations": None,
                        "audio": None,
                        "content": "Test response content",
                        "function_call": None,
                        "refusal": None,
                        "role": "assistant",
                        "tool_calls": None,
                    },
                }
            ],
            "created": 1234567890,
            "id": "chatcmpl-test-123",
            "model": "gpt-4o",
            "object": "chat.completion",
            "service_tier": None,
            "system_fingerprint": None,
            "usage": {
                "completion_tokens": 20,
                "completion_tokens_details": None,
                "prompt_tokens": 10,
                "prompt_tokens_details": None,
                "total_tokens": 30,
            },
        }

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

        result = await ai_service_real_mode.create_response(system_prompt)

        assert result.id == "chatcmpl-test-123"
        assert result.model == "gpt-4o"
        assert result.choices[0].message.content == "Test response content"
        assert result.model_dump() == expected_output

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_with_custom_model_sends_model_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that create_response sends the specified model in request."""
        system_prompt = "You are a helpful assistant."

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_response(
            system_prompt,
            model="gpt-3.5-turbo",
        )

        assert route.called
        request_data = json.loads(route.calls[0].request.content)
        assert request_data["model"] == "gpt-3.5-turbo"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_with_o3_model_sends_reasoning_effort_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that o3 models send reasoning_effort parameter in request."""
        system_prompt = "You are a helpful assistant."

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_response(
            system_prompt,
            model="o3-mini",
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["reasoning_effort"] == "low"
        assert "temperature" not in request_data
        assert "max_tokens" not in request_data

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_with_o1_model_sends_reasoning_effort_in_request(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that o1 models send reasoning_effort parameter in request."""
        system_prompt = "You are a helpful assistant."

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_response(
            system_prompt,
            model="o1-preview",
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["reasoning_effort"] == "low"

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_non_reasoning_model_sends_temperature_and_max_tokens(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that non-reasoning models send temperature and max_tokens in request."""
        system_prompt = "You are a helpful assistant."

        route = respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=make_chat_completion_response())
        )

        await ai_service_real_mode.create_response(
            system_prompt,
            model="gpt-4o",
            temperature=0.5,
            max_output_tokens=2000,
        )

        request_data = json.loads(route.calls[0].request.content)
        assert request_data["temperature"] == 0.5
        assert request_data["max_tokens"] == 2000
        assert "reasoning_effort" not in request_data


class TestCreateResponseMockMode:
    """Tests for mock mode response creation."""

    @pytest.mark.asyncio
    async def test_create_response_mock_mode_returns_mock_chat_completion(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock mode returns mock ChatCompletion without API call."""
        system_prompt = "You are a helpful assistant."

        result = await ai_service_mock_mode.create_response(system_prompt)

        assert result.id == "mock_response"
        assert result.object == "chat.completion"

    @pytest.mark.asyncio
    async def test_create_response_mock_response_structure(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock response has correct structure."""
        system_prompt = "You are a helpful assistant."

        result = await ai_service_mock_mode.create_response(system_prompt)

        assert result.choices[0].message.content == "Mock response"
        assert result.choices[0].message.role == "assistant"
        assert result.choices[0].finish_reason == "stop"
        assert result.usage is not None
        assert result.usage.total_tokens == 15

    @pytest.mark.asyncio
    async def test_create_response_mock_mode_uses_provided_model(
        self,
        ai_service_mock_mode: AIService,
    ) -> None:
        """Test that mock mode uses the provided model in response."""
        system_prompt = "You are a helpful assistant."

        result = await ai_service_mock_mode.create_response(
            system_prompt,
            model="custom-model",
        )

        assert result.model == "custom-model"


class TestCreateResponseRetryLogic:
    """Tests for response creation retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_rate_limit_error_raises_retry_with_delay_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that rate limit error raises Retry with defer=5."""
        system_prompt = "You are a helpful assistant."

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
            await ai_service_real_mode.create_response(system_prompt)

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_timeout_exception_raises_retry_with_delay_10(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that timeout exception raises Retry with defer=10."""
        system_prompt = "You are a helpful assistant."

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(side_effect=httpx.TimeoutException("Request timed out"))

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response(system_prompt)

        assert exc_info.value.defer_score == 10000

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_connection_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that connection error raises Retry with defer=7.5."""
        system_prompt = "You are a helpful assistant."

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(side_effect=httpx.ConnectError("Connection refused"))

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response(system_prompt)

        assert exc_info.value.defer_score == 7500

    @pytest.mark.asyncio
    @respx.mock
    async def test_create_response_server_error_raises_retry_with_delay_7_5(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that server error raises Retry with defer=7.5."""
        system_prompt = "You are a helpful assistant."

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                500,
                json=make_openai_error_response(
                    error_type="server_error",
                    message="Server error",
                ),
            )
        )

        with pytest.raises(Retry) as exc_info:
            await ai_service_real_mode.create_response(system_prompt)

        assert exc_info.value.defer_score == 7500
