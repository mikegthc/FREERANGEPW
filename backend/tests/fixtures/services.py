"""Service mock fixtures for testing.

This module provides fixtures that mock external API calls to prevent real network requests during tests.
"""

from collections.abc import Generator
from typing import Any

import httpx
import pytest
import respx

from src.app.services.ai_service import (
    AIService,
    CompetitorInsightRequest,
    PerformanceMetricsInsightRequest,
    TrackedPageInsightRequest,
)
from src.app.services.firecrawl import FIRECRAWL_API_URL, FirecrawlService
from src.app.services.google_ads_service import GoogleAdsService
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushService,
)
from src.app.services.serp_service import (
    SerpApiKeywordRequest,
    SerpApiRequest,
    SerpService,
)

# OpenAI API URL constants
OPENAI_API_BASE_URL = "https://api.openai.com/v1"
OPENAI_CHAT_COMPLETIONS_URL = f"{OPENAI_API_BASE_URL}/chat/completions"
OPENAI_EMBEDDINGS_URL = f"{OPENAI_API_BASE_URL}/embeddings"
OPENAI_RESPONSES_URL = f"{OPENAI_API_BASE_URL}/responses"

# SerpAPI URL constants
SERPAPI_BASE_URL = "https://serpapi.com/search"

# Semrush API URL constants
SEMRUSH_API_URL = "https://api.semrush.com/"


def make_chat_completion_response(
    content: str = "Test response content",
    model: str = "gpt-4o",
    completion_id: str = "chatcmpl-test-123",
    prompt_tokens: int = 10,
    completion_tokens: int = 20,
    finish_reason: str = "stop",
) -> dict[str, Any]:
    """Create an OpenAI chat completion API response dict.

    This returns a dict suitable for use with httpx.Response(json=...).
    """
    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": 1234567890,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def make_embedding_response(
    embedding: list[float] | None = None,
    model: str = "text-embedding-3-small",
    prompt_tokens: int = 5,
) -> dict[str, Any]:
    """Create an OpenAI embedding API response dict.

    This returns a dict suitable for use with httpx.Response(json=...).
    """
    if embedding is None:
        embedding = [0.1] * 1536

    return {
        "object": "list",
        "data": [
            {
                "object": "embedding",
                "index": 0,
                "embedding": embedding,
            }
        ],
        "model": model,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "total_tokens": prompt_tokens,
        },
    }


def make_openai_error_response(
    error_type: str = "rate_limit_error",
    message: str = "Rate limit exceeded",
    code: str | None = None,
) -> dict[str, Any]:
    """Create an OpenAI API error response dict."""
    error: dict[str, Any] = {
        "message": message,
        "type": error_type,
    }
    if code:
        error["code"] = code
    return {"error": error}


def make_serp_search_response(
    organic_results: list[dict[str, Any]] | None = None,
    num_results: int = 10,
) -> dict[str, Any]:
    """Create a SerpAPI search response dict.

    This returns a dict suitable for use with httpx.Response(json=...).
    """
    if organic_results is None:
        organic_results = [
            {
                "position": i,
                "title": f"Result {i} Title",
                "link": f"https://example{i}.com/page",
                "displayed_link": f"example{i}.com",
                "snippet": f"This is the snippet for result {i}.",
                "domain": f"example{i}.com",
            }
            for i in range(1, num_results + 1)
        ]

    return {
        "search_metadata": {
            "id": "test-search-id",
            "status": "Success",
            "json_endpoint": "https://serpapi.com/searches/test/test.json",
            "created_at": "2024-01-15 10:00:00 UTC",
            "processed_at": "2024-01-15 10:00:01 UTC",
            "google_url": "https://www.google.com/search?q=test",
            "raw_html_file": "https://serpapi.com/searches/test/test.html",
            "total_time_taken": 1.5,
        },
        "search_parameters": {
            "engine": "google_light",
            "q": "test query",
            "gl": "DE",
            "hl": "de",
            "google_domain": "google.de",
        },
        "search_information": {
            "organic_results_state": "Results for exact spelling",
            "query_displayed": "test query",
            "total_results": 1000000,
            "time_taken_displayed": 0.5,
        },
        "organic_results": organic_results,
    }


def make_serp_autocomplete_response(
    keywords: list[str] | None = None,
) -> dict[str, Any]:
    """Create a SerpAPI autocomplete response dict.

    This returns a dict suitable for use with httpx.Response(json=...).
    """
    if keywords is None:
        keywords = ["test keyword 1", "test keyword 2", "test keyword 3"]

    return {
        "search_metadata": {
            "id": "test-autocomplete-id",
            "status": "Success",
            "json_endpoint": "https://serpapi.com/searches/test/test.json",
            "created_at": "2024-01-15 10:00:00 UTC",
            "processed_at": "2024-01-15 10:00:01 UTC",
            "total_time_taken": 0.5,
        },
        "search_parameters": {
            "engine": "google_autocomplete",
            "q": "test",
            "gl": "DE",
            "hl": "de",
            "google_domain": "google.de",
        },
        "suggestions": [{"value": kw} for kw in keywords],
    }


def make_serp_error_response(
    error_message: str = "Your API key is invalid.",
) -> dict[str, Any]:
    """Create a SerpAPI error response dict."""
    return {"error": error_message}


def make_semrush_keyword_csv_response(
    keywords: list[dict[str, Any]] | None = None,
    num_results: int = 5,
) -> str:
    """Create a Semrush keyword API CSV response.

    Semrush returns CSV data with semicolon delimiter.
    Columns: Keyword;Search Volume;Keyword Difficulty;Intents

    Args:
        keywords: List of keyword dicts with keys: keyword, volume, kd, intents
        num_results: Number of results to generate if keywords not provided

    Returns:
        CSV string suitable for use with httpx.Response(text=...).
    """
    if keywords is None:
        keywords = [
            {
                "keyword": f"test keyword {i}",
                "volume": 100 * i,
                "kd": 10 + i,
                "intents": "0, 1",
            }
            for i in range(1, num_results + 1)
        ]

    lines = ["Keyword;Search Volume;Keyword Difficulty;Intent"]
    for kw in keywords:
        lines.append(f"{kw['keyword']};{kw['volume']};{kw['kd']};{kw['intents']}")

    return "\n".join(lines)


def make_semrush_error_response(
    error_code: int = 50,
    error_message: str = "NOTHING FOUND",
) -> str:
    """Create a Semrush API error response.

    Semrush returns errors in the format: ERROR {code} :: {message}
    """
    return f"ERROR {error_code} :: {error_message}"


@pytest.fixture
def ai_service_mock_mode() -> AIService:
    """Create AIService in mock mode for testing.

    Returns an AIService configured with mock=True, no real API calls.
    """
    return AIService(api_key="test-key", mock=True)


@pytest.fixture
def ai_service_real_mode() -> AIService:
    """Create AIService in real mode for testing with mocked HTTP.

    Returns an AIService configured with mock=False. Use with @respx.mock decorator to mock HTTP requests.
    """
    return AIService(api_key="test-api-key", mock=False)


@pytest.fixture
def sample_competitor_insight_request() -> CompetitorInsightRequest:
    """Create a sample CompetitorInsightRequest."""
    return CompetitorInsightRequest(
        url="https://example.com/competitor-page",
        domain="example.com",
        content="This is sample competitor content for SEO analysis.",
        language="en",
    )


@pytest.fixture
def sample_tracked_page_insight_request() -> TrackedPageInsightRequest:
    """Create a sample TrackedPageInsightRequest."""
    return TrackedPageInsightRequest(
        url="https://mysite.com/page",
        title="Test Page Title",
        description="Test page description for SEO",
        content="This is the main content of the tracked page.",
        tech_data={"load_time": 1.5, "mobile_friendly": True},
        language="en",
    )


@pytest.fixture
def sample_performance_metrics_request() -> PerformanceMetricsInsightRequest:
    """Create a sample PerformanceMetricsInsightRequest."""
    return PerformanceMetricsInsightRequest(
        url="https://mysite.com/page",
        time_period="last_30_days",
        impressions=10000,
        clicks=500,
        ctr=0.05,
        position=5.5,
        additional_metrics={"top_queries": ["query1", "query2"]},
        language="en",
    )


@pytest.fixture
def mock_serp_service() -> SerpService:
    """Create a mock SerpService for testing.

    Returns a SerpService instance configured with mock=True.
    """
    return SerpService(mock=True)


@pytest.fixture
def serp_service_real_mode() -> SerpService:
    """Create SerpService in real mode for testing with mocked HTTP.

    Returns a SerpService configured with mock=False.
    Use with @respx.mock decorator to mock HTTP requests.

    Example:
        @respx.mock
        async def test_something(serp_service_real_mode):
            respx.get(SERPAPI_BASE_URL).mock(
                return_value=httpx.Response(200, json=make_serp_search_response())
            )
            result = await serp_service_real_mode.search(request)
    """
    return SerpService(api_key="test-api-key", mock=False)


@pytest.fixture
def sample_serp_request() -> SerpApiRequest:
    """Create a sample SerpApiRequest for testing."""
    return SerpApiRequest(
        query="test seo query",
        gl="DE",
        hl="de",
        location="Germany",
        google_domain="google.de",
        offset=0,
        num_results=10,
    )


@pytest.fixture
def sample_serp_keyword_request() -> SerpApiKeywordRequest:
    """Create a sample SerpApiKeywordRequest for testing."""
    return SerpApiKeywordRequest(
        query="test keyword",
        gl="DE",
        hl="de",
        google_domain="google.de",
    )


@pytest.fixture
def serp_service_with_default_response() -> Generator[SerpService]:
    """Create a SerpService with pre-mocked default response.

    Sets up respx to return the default successful response for any request
    to the SerpAPI. No need for @respx.mock decorator.

    Example:
        async def test_something(serp_service_with_default_response):
            result = await serp_service_with_default_response.search(request)
            assert len(result.organic_results) == 10
    """
    with respx.mock:
        respx.get(SERPAPI_BASE_URL).mock(
            return_value=httpx.Response(200, json=make_serp_search_response())
        )
        yield SerpService(api_key="test-api-key", mock=False)


@pytest.fixture
def mock_semrush_service() -> SemrushService:
    """Create a mock SemrushService for testing.

    Returns a SemrushService instance configured with mock=True.
    """
    return SemrushService(mock=True)


@pytest.fixture
def semrush_service_real_mode() -> SemrushService:
    """Create SemrushService in real mode for testing with mocked HTTP.

    Returns a SemrushService configured with mock=False.
    Use with @respx.mock decorator to mock HTTP requests.

    Example:
        @respx.mock
        async def test_something(semrush_service_real_mode):
            respx.get(SEMRUSH_API_URL).mock(
                return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
            )
            result = await semrush_service_real_mode.get_related_keywords(request)
    """
    return SemrushService(api_key="test-api-key", mock=False)


@pytest.fixture
def sample_semrush_keyword_request() -> SemrushKeywordRequest:
    """Create a sample SemrushKeywordRequest for testing."""
    return SemrushKeywordRequest(
        keyword="seo optimization",
        database="de",
        keyword_count=10,
    )


@pytest.fixture
def sample_semrush_keyword_data_request() -> SemrushKeywordDataRequest:
    """Create a sample SemrushKeywordDataRequest for testing."""
    return SemrushKeywordDataRequest(
        keywords=["seo tips", "seo tools", "seo strategy"],
        database="de",
    )


@pytest.fixture
def semrush_service_with_default_response() -> Generator[SemrushService]:
    """Create a SemrushService with pre-mocked default response.

    Sets up respx to return the default successful response for any request
    to the Semrush API. No need for @respx.mock decorator.

    Example:
        async def test_something(semrush_service_with_default_response):
            result = await semrush_service_with_default_response.get_related_keywords(request)
            assert len(result.data) == 5
    """
    with respx.mock:
        respx.get(SEMRUSH_API_URL).mock(
            return_value=httpx.Response(200, text=make_semrush_keyword_csv_response())
        )
        yield SemrushService(api_key="test-api-key", mock=False)


@pytest.fixture
def firecrawl_service() -> FirecrawlService:
    """Create a FirecrawlService for testing with respx mocks.

    Returns a FirecrawlService instance with a test API key and mock=False. Use with @respx.mock decorator to mock HTTP
    requests.
    """
    return FirecrawlService(api_key="test-api-key", mock=False)


@pytest.fixture
def firecrawl_api_response() -> dict[str, Any]:
    """Create a default successful Firecrawl API response.

    Based on Firecrawl API documentation:
    https://docs.firecrawl.dev/api-reference/endpoint/scrape

    Returns a dict matching the Firecrawl API response schema.
    Use with respx to mock API responses.

    Example:
        @respx.mock
        async def test_something(firecrawl_service, firecrawl_api_response):
            respx.post(FIRECRAWL_API_URL).mock(
                return_value=httpx.Response(200, json=firecrawl_api_response)
            )
            result = await firecrawl_service.scrape_url("https://example.com")
    """
    return {
        "success": True,
        "data": {
            "markdown": "# Example Page\n\nThis is example content for testing.",
            "html": "<h1>Example Page</h1><p>This is example content for testing.</p>",
            "rawHtml": "<html><body><h1>Example Page</h1><p>This is example content for testing.</p></body></html>",
            "summary": None,
            "screenshot": None,
            "links": ["https://example.com/about", "https://example.com/contact"],
            "actions": {
                "screenshots": [],
                "scrapes": [],
                "javascriptReturns": [],
                "pdfs": [],
            },
            "metadata": {
                "title": "Example Page",
                "description": "An example page description for testing",
                "language": "en",
                "sourceURL": "https://example.com",
                "keywords": "example, test",
                "ogLocaleAlternate": [],
                "statusCode": 200,
                "error": None,
            },
            "warning": None,
            "llm_extraction": None,
            "changeTracking": None,
            "branding": None,
        },
    }


@pytest.fixture
def mock_firecrawl_service() -> FirecrawlService:
    """Create a mock FirecrawlService for testing.

    Returns a FirecrawlService instance configured with mock=True.
    """
    return FirecrawlService(mock=True)


@pytest.fixture
def firecrawl_service_with_default_response(
    firecrawl_api_response: dict[str, Any],
) -> Generator[FirecrawlService]:
    """Create a FirecrawlService with pre-mocked default response.

    Sets up respx to return the default successful response for any request
    to the Firecrawl API. No need for @respx.mock decorator.

    Example:
        async def test_something(firecrawl_service_with_default_response):
            result = await firecrawl_service_with_default_response.scrape_url("https://example.com")
            assert result["success"] is True
    """
    with respx.mock:
        respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=firecrawl_api_response)
        )
        yield FirecrawlService(api_key="test-api-key", mock=False)


@pytest.fixture
def mock_google_ads_service() -> GoogleAdsService:
    """Create a mock GoogleAdsService for testing.

    Returns a GoogleAdsService instance.
    Note: GoogleAdsService doesn't have a mock parameter but can be configured
    with mock credentials for testing.
    """
    return GoogleAdsService()
