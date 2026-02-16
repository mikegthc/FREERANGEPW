"""Mock AIService with realistic responses.

This module provides a mock implementation of AIService that returns realistic responses for testing without making
actual OpenAI API calls.
"""

import json
import random
from typing import Any
from unittest.mock import AsyncMock, MagicMock


class MockChatCompletion:
    """Mock OpenAI ChatCompletion response."""

    def __init__(self, content: str, model: str = "gpt-4"):
        self.id = f"chatcmpl-mock-{random.randint(1000, 9999)}"
        self.object = "chat.completion"
        self.model = model
        self.choices = [MockChoice(content)]
        self.usage = MockUsage()


class MockChoice:
    """Mock ChatCompletion choice."""

    def __init__(self, content: str):
        self.index = 0
        self.message = MockMessage(content)
        self.finish_reason = "stop"


class MockMessage:
    """Mock ChatCompletion message."""

    def __init__(self, content: str):
        self.role = "assistant"
        self.content = content


class MockUsage:
    """Mock token usage."""

    def __init__(self):
        self.prompt_tokens = random.randint(100, 500)
        self.completion_tokens = random.randint(50, 300)
        self.total_tokens = self.prompt_tokens + self.completion_tokens


class MockEmbedding:
    """Mock embedding response."""

    def __init__(self, dimensions: int = 1536):
        self.data = [MockEmbeddingData(dimensions)]
        self.model = "text-embedding-ada-002"
        self.usage = {"prompt_tokens": 10, "total_tokens": 10}


class MockEmbeddingData:
    """Mock embedding data."""

    def __init__(self, dimensions: int = 1536):
        self.embedding = [random.uniform(-1, 1) for _ in range(dimensions)]
        self.index = 0
        self.object = "embedding"


class MockAIService:
    """Mock implementation of AIService with realistic responses.

    This mock provides realistic responses for various AI operations
    including chat completions, keyword extraction, and insights generation.

    Usage:
        mock_service = MockAIService()
        response = await mock_service.create_chat_completion(messages=[...])
    """

    # Sample keywords for extraction responses
    SAMPLE_KEYWORDS = [
        "insurance coverage",
        "health insurance plans",
        "car insurance quotes",
        "life insurance policy",
        "home insurance rates",
        "insurance comparison",
        "best insurance companies",
        "insurance premium",
        "insurance deductible",
        "insurance claim",
        "auto insurance",
        "travel insurance",
        "pet insurance",
        "dental insurance",
        "vision insurance",
    ]

    # Sample competitor insights
    SAMPLE_INSIGHTS = [
        "Strong keyword optimization in meta tags",
        "Comprehensive content covering user intent",
        "Well-structured heading hierarchy (H1-H4)",
        "Internal linking to related topics",
        "Mobile-optimized page layout",
        "Fast page load times (under 2 seconds)",
        "Rich snippet implementation",
        "Clear call-to-action placement",
    ]

    def __init__(self, mock: bool = True, worker_ctx: dict | None = None):
        """Initialize mock AI service.

        Args:
            mock: Always True for mock service
            worker_ctx: Optional worker context (for API compatibility)
        """
        self.mock = True
        self.worker_ctx = worker_ctx
        self.client = MagicMock()

    async def create_chat_completion(
        self,
        messages: list[dict[str, str]],
        model: str = "gpt-4",
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: dict | None = None,
        **kwargs,
    ) -> MockChatCompletion:
        """Return mock chat completion with realistic content.

        Analyzes the prompt to determine what type of response to generate.
        """
        prompt = messages[-1].get("content", "") if messages else ""

        # Determine response type based on prompt content
        if "keyword" in prompt.lower() and ("extract" in prompt.lower() or "find" in prompt.lower()):
            content = self._generate_keyword_extraction_response()
        elif "competitor" in prompt.lower() or "analysis" in prompt.lower():
            content = self._generate_competitor_analysis_response()
        elif "insight" in prompt.lower() or "recommend" in prompt.lower():
            content = self._generate_insights_response()
        elif "json" in prompt.lower() or response_format:
            content = self._generate_json_response()
        else:
            content = self._generate_generic_response()

        return MockChatCompletion(content, model)

    async def create_embedding(
        self,
        text: str | list[str],
        model: str = "text-embedding-ada-002",
        **kwargs,
    ) -> MockEmbedding:
        """Return mock embedding vector."""
        return MockEmbedding()

    async def extract_keywords(
        self,
        text: str,
        max_keywords: int = 20,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock extracted keywords."""
        keywords = random.sample(self.SAMPLE_KEYWORDS, min(max_keywords, len(self.SAMPLE_KEYWORDS)))
        return {
            "keywords": keywords,
            "count": len(keywords),
            "source": "ai_extraction",
        }

    async def generate_competitor_insights(
        self,
        competitor_url: str,
        content: str,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock competitor insights."""
        return {
            "url": competitor_url,
            "strengths": random.sample(self.SAMPLE_INSIGHTS, 3),
            "weaknesses": [
                "Missing schema markup",
                "Limited internal linking",
                "No video content",
            ],
            "recommendations": [
                "Implement FAQ schema",
                "Add more internal links to related content",
                "Consider adding video explanations",
            ],
            "overall_score": random.randint(60, 95),
        }

    async def generate_tracked_page_insights(
        self,
        page_url: str,
        metrics: dict,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock tracked page insights."""
        return {
            "url": page_url,
            "performance_summary": "Page shows moderate organic traffic with room for improvement",
            "keyword_opportunities": random.sample(self.SAMPLE_KEYWORDS, 5),
            "content_suggestions": [
                "Add more comprehensive FAQ section",
                "Include comparison tables",
                "Expand on user intent topics",
            ],
            "technical_recommendations": [
                "Optimize images for faster loading",
                "Implement lazy loading",
                "Add structured data markup",
            ],
        }

    async def generate_performance_metrics_insights(
        self,
        metrics: dict,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock performance metrics insights."""
        return {
            "trend_analysis": "Upward trend in impressions over the last 30 days",
            "ctr_analysis": "CTR is below average for this keyword category",
            "position_analysis": "Average position has improved by 2.5 spots",
            "recommendations": [
                "Optimize title tags to improve CTR",
                "Add more comprehensive content to improve rankings",
                "Build quality backlinks to boost authority",
            ],
        }

    def _generate_keyword_extraction_response(self) -> str:
        """Generate mock keyword extraction response."""
        keywords = random.sample(self.SAMPLE_KEYWORDS, random.randint(8, 15))
        return json.dumps(
            {
                "keywords": [{"text": kw, "relevance": round(random.uniform(0.5, 1.0), 2)} for kw in keywords],
                "primary_keyword": keywords[0] if keywords else None,
            }
        )

    def _generate_competitor_analysis_response(self) -> str:
        """Generate mock competitor analysis response."""
        return """## Competitor Analysis

### Strengths
- Comprehensive content covering multiple aspects of the topic
- Strong internal linking structure
- Well-optimized meta tags and headings

### Weaknesses
- Missing FAQ schema markup
- Limited multimedia content
- Slow mobile page speed

### Recommendations
1. Add structured data markup for rich snippets
2. Include video content to increase engagement
3. Optimize images for faster loading times

### Content Gaps
- Missing comparison tables
- No user testimonials
- Limited coverage of related topics"""

    def _generate_insights_response(self) -> str:
        """Generate mock insights response."""
        insights = random.sample(self.SAMPLE_INSIGHTS, 4)
        return "\n".join([f"- {insight}" for insight in insights])

    def _generate_json_response(self) -> str:
        """Generate mock JSON response."""
        return json.dumps(
            {
                "status": "success",
                "data": {
                    "score": random.randint(60, 95),
                    "recommendations": random.sample(self.SAMPLE_INSIGHTS, 3),
                },
            }
        )

    def _generate_generic_response(self) -> str:
        """Generate generic mock response."""
        return "This is a mock AI response for testing purposes. The actual service would provide detailed analysis based on the input provided."


# Export for convenience
__all__ = ["MockAIService", "MockChatCompletion", "MockEmbedding"]
