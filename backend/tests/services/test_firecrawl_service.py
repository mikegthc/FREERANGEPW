"""Tests for FirecrawlService."""

import json
from typing import Any
from unittest.mock import patch

import httpx
import pytest
import respx

from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.services.firecrawl import EXCLUDED_TAGS, FIRECRAWL_API_URL, FirecrawlService


def make_successful_response(url: str = "https://example.com") -> dict[str, Any]:
    """Create a successful Firecrawl API response matching official API schema.

    Based on Firecrawl API documentation:
    https://docs.firecrawl.dev/api-reference/endpoint/scrape
    """
    return {
        "success": True,
        "data": {
            "markdown": "# Example\n\nThis is example content.",
            "html": "<h1>Example</h1><p>This is example content.</p>",
            "rawHtml": "<html><body><h1>Example</h1><p>This is example content.</p></body></html>",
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
                "description": "An example page description",
                "language": "en",
                "sourceURL": url,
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


class TestFirecrawlServiceScrapeUrl:
    """Tests for FirecrawlService.scrape_url() method."""

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_success_returns_expected_structure(self, firecrawl_service: FirecrawlService) -> None:
        """Test successful URL scraping returns correct response structure."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": True,
            "error": None,
            "data": {
                "markdown": "# Example\n\nThis is example content.",
                "html": "<h1>Example</h1><p>This is example content.</p>",
                "rawHtml": "<html><body><h1>Example</h1><p>This is example content.</p></body></html>",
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
                    "description": "An example page description",
                    "language": "en",
                    "sourceURL": url,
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

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_sends_correct_request_payload(self, firecrawl_service: FirecrawlService) -> None:
        """Test that scrape_url sends correct request payload to API."""
        url = "https://example.com/page"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        await firecrawl_service.scrape_url(url)

        assert route.called
        request = route.calls[0].request
        request_data = json.loads(request.content)

        assert request_data == {
            "url": url,
            "formats": ["markdown", "html", "rawHtml"],
            "onlyMainContent": True,
            "excludeTags": EXCLUDED_TAGS,
            "waitFor": 5000,
            "blockAds": True,
            "timeout": 30000,
            "proxy": "basic",
        }

        assert request.headers["Authorization"] == "Bearer test-api-key"
        assert request.headers["Content-Type"] == "application/json"

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_with_geolocation_includes_location_in_request(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that geolocation params are included in the API request."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        await firecrawl_service.scrape_url(url, origin_country="DE", language="de")

        request_data = json.loads(route.calls[0].request.content)

        assert request_data["location"] == {"country": "DE", "languages": ["de-DE"]}
        assert request_data["proxy"] == "basic"

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "origin_country,language,expected_languages",
        [
            ("AU", "en", ["en-AU"]),
            ("IE", "en", ["en-IE"]),
            ("US", "en", ["en-US"]),
            ("GB", "en", ["en-US"]),  # Default English
            ("DE", "de", ["de-DE"]),
            ("CH", "de", ["de-CH"]),
            ("AT", "de", ["de-DE"]),  # Default German
            ("CZ", "cs", ["cs-CZ"]),
            ("FR", "fr", ["fr"]),  # Unknown language uses code directly
            ("ES", "es", ["es"]),
            ("IT", "it", ["it"]),
        ],
    )
    async def test_scrape_url_language_mapping(
        self, firecrawl_service: FirecrawlService, origin_country: str, language: str, expected_languages: list[str]
    ) -> None:
        """Test that language codes are mapped correctly for different country/language combinations."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        await firecrawl_service.scrape_url(url, origin_country=origin_country, language=language)

        request_data = json.loads(route.calls[0].request.content)

        assert request_data["location"]["country"] == origin_country
        assert request_data["location"]["languages"] == expected_languages

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "url,should_have_custom_header",
        [
            ("https://www.allianz.de/some-page", True),
            ("https://allianz.de/page", True),
            ("https://subdomain.allianz.de/path", True),
            ("https://www.allianz.com/page", False),  # .com not .de
            ("https://www.allianz.at/page", False),  # .at not .de
            ("https://www.example.de/page", False),  # Not allianz domain
            ("https://allianz-partner.de/page", True),
        ],
    )
    async def test_scrape_url_allianz_domain_custom_user_agent(
        self, firecrawl_service: FirecrawlService, url: str, should_have_custom_header: bool
    ) -> None:
        """Test that only Allianz .de domains get custom user-agent header."""
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        await firecrawl_service.scrape_url(url)

        request_data = json.loads(route.calls[0].request.content)

        if should_have_custom_header:
            assert request_data["headers"] == {"user-agent": "eCD-Tests"}
        else:
            assert "headers" not in request_data

    @pytest.mark.asyncio
    async def test_scrape_url_missing_api_key_returns_error(self) -> None:
        """Test that missing API key returns error response."""
        service = FirecrawlService(api_key="", mock=False)

        result = await service.scrape_url("https://example.com")

        assert result == {
            "success": False,
            "error": "Firecrawl API key not configured",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_api_returns_success_false_returns_error(self, firecrawl_service: FirecrawlService) -> None:
        """Test that API returning success=False is handled properly."""
        url = "https://example.com"
        api_response = {"success": False, "error": "Rate limit exceeded"}

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": False,
            "error": "Rate limit exceeded",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "missing_field,response_data",
        [
            ("rawHtml", {"markdown": "# Test", "metadata": {"title": "Test"}}),
            ("markdown", {"rawHtml": "<html></html>", "metadata": {"title": "Test"}}),
            ("metadata", {"markdown": "# Test", "rawHtml": "<html></html>"}),
        ],
    )
    async def test_scrape_url_missing_required_fields_returns_error(
        self, firecrawl_service: FirecrawlService, missing_field: str, response_data: dict[str, Any]
    ) -> None:
        """Test that missing required fields in response returns error."""
        url = "https://example.com"
        api_response = {"success": True, "data": response_data}

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        result = await firecrawl_service.scrape_url(url)

        assert result["success"] is False
        assert missing_field in result["error"]
        assert result["data"] is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_empty_html_returns_error(self, firecrawl_service: FirecrawlService) -> None:
        """Test that empty HTML content returns error."""
        url = "https://example.com"
        api_response = {
            "success": True,
            "data": {
                "markdown": "",
                "html": "",
                "rawHtml": "",
                "metadata": {"title": "Test", "sourceURL": url, "statusCode": 200},
            },
        }

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": False,
            "error": "Empty HTML content in response",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "input_markdown,expected_markdown",
        [
            ("# Example\u200b content", "# Example content"),  # Zero-width space
            ("# Example\u200c content", "# Example content"),  # Zero-width non-joiner
            ("# Example\u200d content", "# Example content"),  # Zero-width joiner
            ("# Example\u2060 content", "# Example content"),  # Word joiner
            ("# Example\u00ad content", "# Example content"),  # Soft hyphen
            ("# \u200bExample\u200c\u200d content\u2060", "# Example content"),  # Multiple
            ("# Example content", "# Example content"),  # No zero-width chars
        ],
    )
    async def test_scrape_url_removes_zero_width_characters_from_markdown(
        self, firecrawl_service: FirecrawlService, input_markdown: str, expected_markdown: str
    ) -> None:
        """Test that zero-width characters are removed from markdown."""
        url = "https://example.com"
        api_response = {
            "success": True,
            "data": {
                "markdown": input_markdown,
                "html": "<h1>Example</h1>",
                "rawHtml": "<html><body><h1>Example</h1></body></html>",
                "metadata": {"title": "Test", "sourceURL": url, "statusCode": 200},
            },
        }

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200, json=api_response))

        result = await firecrawl_service.scrape_url(url)

        assert result["success"] is True
        assert result["data"]["markdown"] == expected_markdown

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_invalid_json_response_returns_error(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test handling of non-JSON response from API."""
        url = "https://example.com"

        respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, content=b"not valid json")
        )

        result = await firecrawl_service.scrape_url(url)

        assert result["success"] is False
        assert result["data"] is None

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_non_dict_response_returns_error(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test handling of non-dict response (e.g., list) from API."""
        url = "https://example.com"

        respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=["not", "a", "dict"])
        )

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": False,
            "error": "Invalid response format from Firecrawl API: <class 'list'>",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_enum_origin_country_extracts_value(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that enum origin_country has .value extracted."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=api_response)
        )

        await firecrawl_service.scrape_url(
            url, origin_country=CountryEnum.DE, language=LanguageEnum.DE
        )

        request_data = json.loads(route.calls[0].request.content)

        assert request_data["location"] == {"country": "DE", "languages": ["de-DE"]}

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_country_without_language_no_languages_array(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that specifying country without language omits languages array."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=api_response)
        )

        await firecrawl_service.scrape_url(url, origin_country="DE", language=None)

        request_data = json.loads(route.calls[0].request.content)

        assert request_data["location"] == {"country": "DE"}
        assert "languages" not in request_data["location"]

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_allianz_domain_with_geolocation(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that Allianz .de domain with geolocation includes both headers and location."""
        url = "https://www.allianz.de/some-page"
        api_response = make_successful_response(url)

        route = respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=api_response)
        )

        await firecrawl_service.scrape_url(url, origin_country="DE", language="de")

        request_data = json.loads(route.calls[0].request.content)

        assert request_data["headers"] == {"user-agent": "eCD-Tests"}
        assert request_data["location"] == {"country": "DE", "languages": ["de-DE"]}


class TestFirecrawlServiceRetryLogic:
    """Tests for FirecrawlService retry logic."""

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize("num_failures", [1, 2, 3])
    async def test_scrape_url_timeout_408_retries_then_succeeds(
        self, firecrawl_service: FirecrawlService, num_failures: int
    ) -> None:
        """Test that 408 timeout triggers retry and eventually succeeds."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        responses = [httpx.Response(408, json={"error": "Timeout"}) for _ in range(num_failures)]
        responses.append(httpx.Response(200, json=api_response))

        route = respx.post(FIRECRAWL_API_URL).mock(side_effect=responses)

        with patch("src.app.services.firecrawl.asyncio.sleep", return_value=None):
            result = await firecrawl_service.scrape_url(url)

        assert result["success"] is True
        assert route.call_count == num_failures + 1

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_server_error_500_retries_without_location(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that 500 error with location triggers retry without location."""
        url = "https://example.com"
        api_response = make_successful_response(url)

        calls = []

        def handle_request(request):
            request_data = json.loads(request.content)
            calls.append(request_data)

            if len(calls) == 1:
                return httpx.Response(500, json={"error": "Internal Server Error"})
            else:
                return httpx.Response(200, json=api_response)

        respx.post(FIRECRAWL_API_URL).mock(side_effect=handle_request)

        result = await firecrawl_service.scrape_url(url, origin_country="DE", language="de")

        assert result["success"] is True
        assert len(calls) == 2
        assert "location" in calls[0]
        assert calls[0]["location"] == {"country": "DE", "languages": ["de-DE"]}
        assert "location" not in calls[1]

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_client_timeout_returns_circuit_breaker_error(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that client timeout returns error with circuit breaker message.

        With circuit breaker integration, TimeoutException is wrapped and returned as an error response rather than
        triggering internal retry logic.
        """
        url = "https://example.com"

        respx.post(FIRECRAWL_API_URL).mock(side_effect=httpx.TimeoutException("Connection timed out"))

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": False,
            "error": "Error in circuit firecrawl-api: Connection timed out",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_http_error_fallback_uses_stealth_proxy(self, firecrawl_service: FirecrawlService) -> None:
        """Test that HTTP errors trigger stealth proxy fallback.

        The stealth proxy fallback in scrape_url catches HTTPStatusError (not circuit-breaker-wrapped timeouts). After
        408 retries are exhausted, it falls back to stealth proxy.
        """
        url = "https://example.com"
        api_response = make_successful_response(url)

        calls: list[dict[str, Any]] = []

        def handle_request(request: httpx.Request) -> httpx.Response:
            request_data = json.loads(request.content)
            calls.append(request_data)

            # First 4 calls (1 initial + 3 retries) return 408 timeout
            if len(calls) <= 4:
                return httpx.Response(408, json={"error": "Request Timeout"})
            # Final stealth proxy call succeeds
            return httpx.Response(200, json=api_response)

        respx.post(FIRECRAWL_API_URL).mock(side_effect=handle_request)

        with patch("src.app.services.firecrawl.asyncio.sleep", return_value=None):
            result = await firecrawl_service.scrape_url(url)

        assert result["success"] is True
        assert len(calls) == 5

        # First 4 calls use basic proxy
        for call in calls[:4]:
            assert call["proxy"] == "basic"

        # Final call uses stealth proxy and no geolocation
        assert calls[-1]["proxy"] == "stealth"
        assert "location" not in calls[-1]

    @pytest.mark.asyncio
    @respx.mock
    async def test_scrape_url_connection_error_returns_circuit_breaker_error(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that connection errors return error with circuit breaker message."""
        url = "https://example.com"

        respx.post(FIRECRAWL_API_URL).mock(side_effect=httpx.TimeoutException("Timeout error"))

        result = await firecrawl_service.scrape_url(url)

        assert result == {
            "success": False,
            "error": "Error in circuit firecrawl-api: Timeout error",
            "data": None,
        }

    @pytest.mark.asyncio
    @respx.mock
    @pytest.mark.parametrize(
        "status_code,expected_error_contains",
        [
            (400, "HTTP error 400"),
            (401, "HTTP error 401"),
            (403, "HTTP error 403"),
            (404, "HTTP error 404"),
            (429, "HTTP error 429"),
            (502, "HTTP error 502"),
            (503, "HTTP error 503"),
        ],
    )
    async def test_scrape_url_http_errors_return_error_response(
        self, firecrawl_service: FirecrawlService, status_code: int, expected_error_contains: str
    ) -> None:
        """Test that various HTTP errors return appropriate error responses."""
        url = "https://example.com"

        respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(status_code, json={"error": "Error"}))

        result = await firecrawl_service.scrape_url(url)

        assert result["success"] is False
        assert expected_error_contains in result["error"]
        assert result["data"] is None


class TestFirecrawlServiceMockMode:
    """Tests for FirecrawlService mock mode."""

    @pytest.mark.asyncio
    async def test_scrape_url_mock_mode_returns_generated_content(self, mock_firecrawl_service: FirecrawlService) -> None:
        """Test that mock mode returns generated content without making API calls."""
        url = "https://example.com/test-page"

        result = await mock_firecrawl_service.scrape_url(url)

        assert result["success"] is True
        assert result["data"]["metadata"]["sourceURL"] == url
        assert "Mock content for https://example.com/test-page" in result["data"]["markdown"]
        assert result["data"]["metadata"]["title"] == "Mock page for https://example.com/test-page"

    @pytest.mark.asyncio
    async def test_mock_content_structure_has_all_required_fields(self, mock_firecrawl_service: FirecrawlService) -> None:
        """Test that mock response has all required fields matching real API response."""
        url = "https://example.com"

        result = await mock_firecrawl_service.scrape_url(url)

        # Verify top-level structure
        assert set(result.keys()) == {"success", "data"}
        assert result["success"] is True

        # Verify data fields
        data = result["data"]
        required_data_fields = {"markdown", "html", "rawHtml", "screenshot", "links", "actions", "metadata", "llm_extraction", "warning"}
        assert required_data_fields.issubset(set(data.keys()))

        # Verify metadata fields
        metadata = data["metadata"]
        required_metadata_fields = {"title", "description", "language", "sourceURL", "crawlTimestamp", "statusCode", "error"}
        assert required_metadata_fields.issubset(set(metadata.keys()))

        # Verify metadata values
        assert metadata["statusCode"] == 200
        assert metadata["error"] is None
        assert metadata["language"] == "en"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "url,expected_domain",
        [
            ("https://test-domain.com/page", "test-domain.com"),
            ("https://www.example.org/path/to/page", "www.example.org"),
            ("https://subdomain.site.co.uk/", "subdomain.site.co.uk"),
        ],
    )
    async def test_mock_mode_extracts_domain_for_links(
        self, mock_firecrawl_service: FirecrawlService, url: str, expected_domain: str
    ) -> None:
        """Test that mock mode generates links based on URL domain."""
        result = await mock_firecrawl_service.scrape_url(url)

        links = result["data"]["links"]
        assert f"https://{expected_domain}/about" in links
        assert f"https://{expected_domain}/contact" in links

    @pytest.mark.asyncio
    async def test_mock_mode_does_not_make_api_calls(self, mock_firecrawl_service: FirecrawlService) -> None:
        """Test that mock mode doesn't make any real HTTP requests."""
        url = "https://example.com"

        with respx.mock:
            route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(500))

            result = await mock_firecrawl_service.scrape_url(url)

            assert result["success"] is True
            assert not route.called


class TestFirecrawlServiceInitialization:
    """Tests for FirecrawlService initialization."""

    def test_service_initializes_with_custom_api_key(self) -> None:
        """Test service initializes with custom API key."""
        service = FirecrawlService(api_key="custom-key", mock=False)

        assert service.api_key == "custom-key"
        assert service.mock is False
        assert service.headers == {
            "Authorization": "Bearer custom-key",
            "Content-Type": "application/json",
        }

    def test_service_initializes_with_mock_mode(self) -> None:
        """Test service initializes with mock mode enabled."""
        service = FirecrawlService(api_key="test-key", mock=True)

        assert service.mock is True

    def test_service_has_correct_retry_settings(self) -> None:
        """Test service has correct retry configuration."""
        service = FirecrawlService(api_key="test-key", mock=False)

        assert service.max_retries == 3
        assert service.retry_delay == 5

    def test_service_accepts_worker_context(self) -> None:
        """Test service accepts worker context for resource sharing."""
        worker_ctx: dict[str, str] = {"redis": "mock_redis_connection"}
        service = FirecrawlService(api_key="test-key", mock=False, worker_ctx=worker_ctx)

        assert service.worker_ctx == worker_ctx

    def test_service_uses_circuit_breaker_from_worker_context(self) -> None:
        """Test that existing circuit breaker from worker_ctx is used."""
        existing_cb = CircuitBreaker(
            "existing-firecrawl-test", failure_threshold=10, recovery_timeout=120
        )
        worker_ctx: dict[str, Any] = {"firecrawl_circuit": existing_cb}

        service = FirecrawlService(
            api_key="test-key", mock=False, worker_ctx=worker_ctx
        )

        assert service.circuit_breaker is existing_cb
        assert service.circuit_breaker.failure_threshold == 10
        assert service.circuit_breaker.recovery_timeout == 120

    def test_service_creates_circuit_breaker_when_not_in_worker_context(self) -> None:
        """Test that new circuit breaker is created when not in worker_ctx."""
        worker_ctx: dict[str, str] = {"other_key": "some_value"}

        service = FirecrawlService(
            api_key="test-key", mock=False, worker_ctx=worker_ctx
        )

        assert service.circuit_breaker.name == "firecrawl-api"
        assert service.circuit_breaker.failure_threshold == 5
        assert service.circuit_breaker.recovery_timeout == 60


class TestFirecrawlServiceCircuitBreaker:
    """Tests for FirecrawlService circuit breaker integration."""

    @pytest.mark.asyncio
    async def test_circuit_breaker_open_returns_error(self) -> None:
        """Test that open circuit breaker returns error without making request."""
        # Create circuit breaker and force it to open state
        cb = CircuitBreaker(
            "firecrawl-open-test", failure_threshold=1, recovery_timeout=300
        )
        cb._state = CircuitState.OPEN
        cb._last_failure_time = 999999999999.0  # Far future to keep it open

        worker_ctx: dict[str, CircuitBreaker] = {"firecrawl_circuit": cb}
        service = FirecrawlService(
            api_key="test-key", mock=False, worker_ctx=worker_ctx
        )

        with respx.mock:
            route = respx.post(FIRECRAWL_API_URL).mock(return_value=httpx.Response(200))

            result = await service.scrape_url("https://example.com")

            assert result["success"] is False
            assert "circuit" in result["error"].lower()
            assert not route.called  # No HTTP request should be made

    @pytest.mark.asyncio
    @respx.mock
    async def test_circuit_breaker_failures_increment_count(
        self, firecrawl_service: FirecrawlService
    ) -> None:
        """Test that request failures increment the circuit breaker failure count.

        Note: HTTP status errors (like 500) don't increment failure count because
        the HTTP request itself succeeded. Only exceptions during the request
        (connection errors, timeouts) increment the failure count.
        """
        url = "https://example.com"
        initial_count = firecrawl_service.circuit_breaker._failure_count

        respx.post(FIRECRAWL_API_URL).mock(side_effect=httpx.ConnectError("Connection refused"))

        await firecrawl_service.scrape_url(url)

        assert firecrawl_service.circuit_breaker._failure_count == initial_count + 1

    @pytest.mark.asyncio
    @respx.mock
    async def test_circuit_breaker_success_in_half_open_closes_circuit(self) -> None:
        """Test that successful request in half-open state closes circuit."""
        # Create circuit breaker in half-open state
        cb = CircuitBreaker(
            "firecrawl-halfopen-test", failure_threshold=1, recovery_timeout=0
        )
        cb._state = CircuitState.HALF_OPEN

        worker_ctx: dict[str, CircuitBreaker] = {"firecrawl_circuit": cb}
        service = FirecrawlService(
            api_key="test-key", mock=False, worker_ctx=worker_ctx
        )

        api_response = make_successful_response("https://example.com")
        respx.post(FIRECRAWL_API_URL).mock(
            return_value=httpx.Response(200, json=api_response)
        )

        result = await service.scrape_url("https://example.com")

        assert result["success"] is True
        assert cb._state == CircuitState.CLOSED
        assert cb._failure_count == 0
