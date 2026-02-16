"""Tests for AIService.generate_performance_metrics_insights() method."""

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import (
    AIService,
    PerformanceMetricsInsightRequest,
)

from .conftest import (
    OPENAI_CHAT_COMPLETIONS_URL,
    make_chat_completion_response,
    make_openai_error_response,
)


class TestGeneratePerformanceMetricsInsightsSuccess:
    """Tests for successful performance metrics insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_success_returns_ai_insight_response(
        self,
        ai_service_real_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that generate_performance_metrics_insights returns AIInsightResponse."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(
                    content="## Content Analysis\n- Good structure\n- Clear headings"
                ),
            )
        )

        result = await ai_service_real_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.error is None
        assert result.insights["language"] == "en"

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_response_contains_language(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that response contains language field."""
        request = PerformanceMetricsInsightRequest(
            url="https://mysite.com/page",
            time_period="last_7_days",
            impressions=5000,
            clicks=250,
            ctr=0.05,
            position=4.0,
            additional_metrics={},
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

        result = await ai_service_real_mode.generate_performance_metrics_insights(
            request
        )

        assert result.insights["language"] == "de"

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_response_contains_summary(
        self,
        ai_service_real_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that response contains summary from API response."""
        expected_content = "## Content Analysis\n- Good structure\n- Clear headings"

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content=expected_content),
            )
        )

        result = await ai_service_real_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.insights["summary"] == expected_content


class TestGeneratePerformanceMetricsInsightsMockMode:
    """Tests for mock mode performance metrics insight generation."""

    @pytest.mark.asyncio
    async def test_generate_performance_metrics_insights_mock_mode_returns_predefined_insights(
        self,
        ai_service_mock_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that mock mode returns predefined insights."""
        result = await ai_service_mock_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.error is None
        assert result.insights["language"] == "en"
        assert "mock performance insight" in result.insights["summary"].lower()

    @pytest.mark.asyncio
    async def test_generate_performance_metrics_insights_mock_contains_performance_assessment(
        self,
        ai_service_mock_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that mock response contains performance_assessment."""
        result = await ai_service_mock_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert "analysis" in result.insights
        assert "performance_assessment" in result.insights["analysis"]
        assert "visibility" in result.insights["analysis"]["performance_assessment"].lower()

    @pytest.mark.asyncio
    async def test_generate_performance_metrics_insights_mock_contains_opportunities(
        self,
        ai_service_mock_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that mock response contains opportunities."""
        result = await ai_service_mock_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert "opportunities" in result.insights["analysis"]
        assert result.insights["analysis"]["opportunities"] == [
            "Optimize meta titles for better CTR",
            "Target related keywords",
            "Improve content quality",
            "Add compelling CTAs",
        ]

    @pytest.mark.asyncio
    async def test_generate_performance_metrics_insights_mock_contains_strengths_and_weaknesses(
        self,
        ai_service_mock_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test that mock response contains strengths and weaknesses."""
        result = await ai_service_mock_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.insights["analysis"]["strengths"] == [
            "Good search visibility",
            "Ranking for relevant terms",
        ]
        assert result.insights["analysis"]["weaknesses"] == [
            "Low CTR compared to industry average",
            "Average position could be improved",
        ]


class TestGeneratePerformanceMetricsInsightsLanguageHandling:
    """Tests for language parameter handling."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "language",
        ["de", "en", "fr"],
    )
    async def test_generate_performance_metrics_insights_language_parameter(
        self,
        ai_service_mock_mode: AIService,
        language: str,
    ) -> None:
        """Test that language parameter is correctly used."""
        request = PerformanceMetricsInsightRequest(
            url="https://mysite.com/page",
            time_period="last_30_days",
            impressions=10000,
            clicks=500,
            ctr=0.05,
            position=5.5,
            additional_metrics={},
            language=language,
        )

        result = await ai_service_mock_mode.generate_performance_metrics_insights(
            request
        )

        assert result.insights["language"] == language


class TestGeneratePerformanceMetricsInsightsErrorHandling:
    """Tests for error handling in performance metrics insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_api_error_returns_response_with_error(
        self,
        ai_service_real_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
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

        result = await ai_service_real_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.error is not None
        assert "Failed to generate insights" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_rate_limit_raises_retry(
        self,
        ai_service_real_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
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
            await ai_service_real_mode.generate_performance_metrics_insights(
                sample_performance_metrics_request
            )

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_performance_metrics_insights_empty_content_response(
        self,
        ai_service_real_mode: AIService,
        sample_performance_metrics_request: PerformanceMetricsInsightRequest,
    ) -> None:
        """Test handling of empty content in API response."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content=""),
            )
        )

        result = await ai_service_real_mode.generate_performance_metrics_insights(
            sample_performance_metrics_request
        )

        assert result.insights["summary"] == ""
        assert result.error is None
