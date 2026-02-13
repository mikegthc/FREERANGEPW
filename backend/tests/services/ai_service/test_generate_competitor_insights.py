"""Tests for AIService.generate_competitor_insights() method."""

import httpx
import pytest
import respx
from arq.worker import Retry

from src.app.services.ai_service import (
    AIService,
    CompetitorInsightRequest,
)

from .conftest import (
    OPENAI_CHAT_COMPLETIONS_URL,
    make_chat_completion_response,
    make_openai_error_response,
)


class TestGenerateCompetitorInsightsSuccess:
    """Tests for successful competitor insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_success_returns_ai_insight_response(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that generate_competitor_insights returns AIInsightResponse."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content="## Content Analysis\n- Good structure\n- Clear headings"),
            )
        )

        result = await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.error is None
        assert result.insights["language"] == "en"
        assert result.model_dump() == {
            "error": None,
            "insights": {
                "language": "en",
                "legacy_format": True,
                "summary": "## Content Analysis\n- Good structure\n- Clear headings",
            },
        }

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_response_contains_language(
        self,
        ai_service_real_mode: AIService,
    ) -> None:
        """Test that response contains language field."""
        request = CompetitorInsightRequest(
            url="https://example.com",
            domain="example.com",
            content="Test content",
            language="de",
        )

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content="## Content Analysis\n- Good structure"),
            )
        )

        result = await ai_service_real_mode.generate_competitor_insights(request)

        assert result.insights["language"] == "de"

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_response_contains_summary(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that response contains summary from API response."""
        expected_content = "## Content Analysis\n- Good structure\n- Clear headings"

        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content=expected_content),
            )
        )

        result = await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.insights["summary"] == expected_content

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_response_error_is_none_on_success(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that error field is None on success."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content="## Analysis\n- Point 1"),
            )
        )

        result = await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.error is None


class TestGenerateCompetitorInsightsMockMode:
    """Tests for mock mode competitor insight generation."""

    @pytest.mark.asyncio
    async def test_generate_competitor_insights_mock_mode_returns_predefined_insights(
        self,
        ai_service_mock_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that mock mode returns predefined insights."""
        result = await ai_service_mock_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.error is None
        assert result.insights["language"] == "en"
        assert "mock competitor insight" in result.insights["summary"].lower()

    @pytest.mark.asyncio
    async def test_generate_competitor_insights_mock_contains_analysis_strengths(
        self,
        ai_service_mock_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that mock response contains strengths."""
        result = await ai_service_mock_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert "analysis" in result.insights
        assert "strengths" in result.insights["analysis"]
        assert result.insights["analysis"]["strengths"] == [
            "Good navigation",
            "Fast loading",
            "Mobile friendly",
        ]

    @pytest.mark.asyncio
    async def test_generate_competitor_insights_mock_contains_analysis_weaknesses(
        self,
        ai_service_mock_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that mock response contains weaknesses."""
        result = await ai_service_mock_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.insights["analysis"]["weaknesses"] == [
            "Thin content",
            "Limited keyword targeting",
            "Few backlinks",
        ]

    @pytest.mark.asyncio
    async def test_generate_competitor_insights_mock_contains_recommendations(
        self,
        ai_service_mock_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that mock response contains recommendations."""
        result = await ai_service_mock_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert "recommendations" in result.insights["analysis"]
        assert result.insights["analysis"]["recommendations"] == [
            "Create more in-depth content",
            "Add schema markup",
            "Improve internal linking",
        ]


class TestGenerateCompetitorInsightsLanguageHandling:
    """Tests for language parameter handling."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "language",
        ["de", "fr", "en", "es"],
    )
    async def test_generate_competitor_insights_language_parameter(
        self,
        ai_service_mock_mode: AIService,
        language: str,
    ) -> None:
        """Test that language parameter is correctly used."""
        request = CompetitorInsightRequest(
            url="https://example.com",
            domain="example.com",
            content="Test content",
            language=language,
        )

        result = await ai_service_mock_mode.generate_competitor_insights(request)

        assert result.insights["language"] == language


class TestGenerateCompetitorInsightsErrorHandling:
    """Tests for error handling in competitor insight generation."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_api_error_returns_response_with_error(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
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

        result = await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.error is not None
        assert "Failed to generate insights" in result.error

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_rate_limit_raises_retry(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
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
            await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_quota_error_raises_retry(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test that quota error raises Retry."""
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
            await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert exc_info.value.defer_score == 5000

    @pytest.mark.asyncio
    @respx.mock
    async def test_generate_competitor_insights_empty_content_response(
        self,
        ai_service_real_mode: AIService,
        sample_competitor_insight_request: CompetitorInsightRequest,
    ) -> None:
        """Test handling of empty content in API response."""
        respx.post(OPENAI_CHAT_COMPLETIONS_URL).mock(
            return_value=httpx.Response(
                200,
                json=make_chat_completion_response(content=""),
            )
        )

        result = await ai_service_real_mode.generate_competitor_insights(sample_competitor_insight_request)

        assert result.insights["summary"] == ""
        assert result.error is None
