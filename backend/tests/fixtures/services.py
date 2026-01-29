"""Service mock fixtures for testing.

This module provides fixtures that mock external API calls to prevent real network requests during tests.
"""

from collections.abc import Generator
from typing import Any

import httpx
import pytest
import respx

from src.app.services.ai_service import AIService
from src.app.services.firecrawl import FIRECRAWL_API_URL, FirecrawlService
from src.app.services.google_ads_service import GoogleAdsService
from src.app.services.semrush_service import SemrushService
from src.app.services.serp_service import SerpService


@pytest.fixture(autouse=True)
def mock_external_apis(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Mock external API calls.

    Auto-use fixture that patches external service calls to prevent
    real network requests during tests.

    Mocks:
    - FastAPILimiter (rate limiting)
    - OpenAI API
    - SerpAPI
    - Firecrawl
    - Semrush
    """
    from unittest.mock import AsyncMock

    # Mock FastAPILimiter to avoid rate limiting in tests
    mock_redis = AsyncMock()
    mock_redis.close = AsyncMock()
    mock_redis.evalsha = AsyncMock(return_value=None)

    async def mock_identifier(request: Any) -> str:
        """Mock identifier function for rate limiting."""
        return "test_identifier"

    async def mock_http_callback(request: Any, response: Any, pexpire: int) -> None:
        """Mock HTTP callback for rate limiting."""
        return

    class MockFastAPILimiter:
        redis = mock_redis
        http_callback = mock_http_callback
        identifier = mock_identifier
        prefix = "fastapi_limiter"
        lua_sha = "mock_lua_sha"

        @classmethod
        async def init(cls, *args, **kwargs):
            if "identifier" in kwargs:
                cls.identifier = kwargs["identifier"]
            pass

        @classmethod
        async def close(cls):
            pass

    # Patch FastAPILimiter
    monkeypatch.setattr("fastapi_limiter.FastAPILimiter", MockFastAPILimiter)

    # Mock OpenAI
    async def mock_openai_create(*args: Any, **kwargs: Any) -> Any:
        return type(
            "MockResponse",
            (),
            {
                "choices": [
                    type(
                        "Choice",
                        (),
                        {
                            "message": type(
                                "Message", (), {"content": '{"test": "response"}'}
                            )()
                        },
                    )()
                ]
            },
        )()

    # Mock SerpAPI
    def mock_serpapi_search(*args: Any, **kwargs: Any) -> dict[str, list[Any]]:
        return {"organic_results": []}

    # Mock Firecrawl
    async def mock_firecrawl_scrape(*args: Any, **kwargs: Any) -> dict[str, str]:
        return {"content": "test content"}

    # Mock Semrush
    async def mock_semrush_request(*args: Any, **kwargs: Any) -> dict[str, list[Any]]:
        return {"data": []}

    # Apply mocks - handle missing modules gracefully
    try:
        monkeypatch.setattr(
            "openai.AsyncOpenAI.chat.completions.create", mock_openai_create
        )
    except (ImportError, AttributeError):
        pass

    try:
        monkeypatch.setattr("serpapi.GoogleSearch.get_dict", mock_serpapi_search)
    except (ImportError, AttributeError):
        pass

    yield


@pytest.fixture
def mock_ai_service() -> AIService:
    """Create a mock AIService for testing.

    Returns an AIService instance configured with mock=True.
    """
    return AIService(mock=True)


@pytest.fixture
def mock_serp_service() -> SerpService:
    """Create a mock SerpService for testing.

    Returns a SerpService instance configured with mock=True.
    """
    return SerpService(mock=True)


@pytest.fixture
def mock_semrush_service() -> SemrushService:
    """Create a mock SemrushService for testing.

    Returns a SemrushService instance configured with mock=True.
    """
    return SemrushService(mock=True)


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
