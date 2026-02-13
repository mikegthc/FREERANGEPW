"""Tests for AIService.generate_tracked_page_insights() method."""

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import (
    AIService,
    TrackedPageInsightRequest,
)

from .conftest import (
    OPENAI_CHAT_COMPLETIONS_URL,
    make_chat_completion_response,
    make_openai_error_response,
)


class TestGenerateTrackedPageInsightsSuccess:
    """Tests for successful tracked page insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_success_returns_ai_insight_response(
        self,
        ai_service_real_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that generate_tracked_page_insights returns AIInsightResponse."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(
                    content="## Content Analysis\n- Good structure\n- Clear headings"
                ),
            )
        )

        result = await ai_service_real_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert result.error is None
        assert result.insights["language"] == "en"

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_response_contains_language(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that response contains language field."""
        request = TrackedPageInsightRequest(
            url="https://mysite.com/page",
            title="Test Title",
            description="Test Description",
            content="Test content",
            tech_data={},
            language="de",
        )

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(
                    content="## Content Analysis\n- Good structure"
                ),
            )
        )

        result = await ai_service_real_mode.generate_tracked_page_insights(request)

        assert result.insights["language"] == "de"

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_response_contains_summary(
        self,
        ai_service_real_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that response contains summary from API response."""
        expected_content = "## Content Analysis\n- Good structure\n- Clear headings"

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content=expected_content),
            )
        )

        result = await ai_service_real_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert result.insights["summary"] == expected_content


class TestGenerateTrackedPageInsightsMockMode:
    """Tests for mock mode tracked page insight generation."""

    @pytest.mark.asyncio
    async def test_generate_tracked_page_insights_mock_mode_returns_predefined_insights(
        self,
        ai_service_mock_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that mock mode returns predefined insights."""
        result = await ai_service_mock_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert result.error is None
        assert result.insights["language"] == "en"
        assert "mock tracked page insight" in result.insights["summary"].lower()

    @pytest.mark.asyncio
    async def test_generate_tracked_page_insights_mock_contains_technical_issues(
        self,
        ai_service_mock_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that mock response contains technical_issues."""
        result = await ai_service_mock_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert "analysis" in result.insights
        assert "technical_issues" in result.insights["analysis"]
        assert result.insights["analysis"]["technical_issues"] == [
            "Missing canonical tag",
            "Slow loading images",
            "Mobile rendering issues",
        ]

    @pytest.mark.asyncio
    async def test_generate_tracked_page_insights_mock_contains_content_assessment(
        self,
        ai_service_mock_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that mock response contains content_assessment."""
        result = await ai_service_mock_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert "content_assessment" in result.insights["analysis"]
        assert "comprehensive" in result.insights["analysis"]["content_assessment"].lower()

    @pytest.mark.asyncio
    async def test_generate_tracked_page_insights_mock_contains_recommendations(
        self,
        ai_service_mock_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that mock response contains recommendations."""
        result = await ai_service_mock_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert "recommendations" in result.insights["analysis"]
        assert result.insights["analysis"]["recommendations"] == [
            "Add canonical tag",
            "Optimize images",
            "Improve heading structure",
            "Enhance mobile experience",
        ]


class TestGenerateTrackedPageInsightsLanguageHandling:
    """Tests for language parameter handling."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "language",
        ["de", "en", "fr"],
    )
    async def test_generate_tracked_page_insights_language_parameter(
        self,
        ai_service_mock_mode: AIService,
        language: str,
    ) -> None:
        """Test that language parameter is correctly used."""
        request = TrackedPageInsightRequest(
            url="https://mysite.com/page",
            title="Test Title",
            description="Test Description",
            content="Test content",
            tech_data={},
            language=language,
        )

        result = await ai_service_mock_mode.generate_tracked_page_insights(request)

        assert result.insights["language"] == language


class TestGenerateTrackedPageInsightsErrorHandling:
    """Tests for error handling in tracked page insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_api_error_returns_response_with_error(
        self,
        ai_service_real_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that API errors return AIInsightResponse with error field."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                400,
                json=make_openai_error_response(
                    error_type="invalid_request_error",
                    message="Invalid request",
                ),
            )
        )

        result = await ai_service_real_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert result.error is not None
        assert "Failed to generate insights" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_rate_limit_raises_retry(
        self,
        ai_service_real_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test that rate limit error raises Retry."""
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
            await ai_service_real_mode.generate_tracked_page_insights(
                sample_tracked_page_insight_request
            )

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_tracked_page_insights_empty_content_response(
        self,
        ai_service_real_mode: AIService,
        sample_tracked_page_insight_request: TrackedPageInsightRequest,
    ) -> None:
        """Test handling of empty/None content in API response."""
        # Create response with None content
        response_data = {
            "id": "chatcmpl-test-123",
            "object": "chat.completion",
            "created": 1234567890,
            "model": "gpt-4o",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": None,
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 0,
                "total_tokens": 10,
            },
        }

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(200, json=response_data)
        )

        result = await ai_service_real_mode.generate_tracked_page_insights(
            sample_tracked_page_insight_request
        )

        assert result.insights["summary"] == ""
        assert result.error is None
