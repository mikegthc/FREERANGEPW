"""Firecrawl service for handling web scraping."""

import asyncio
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, cast
from urllib.parse import urlparse

import httpx
from loguru import logger

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker

# Constants
HTTP_TIMEOUT = 45.0  # seconds
CIRCUIT_BREAKER_TIMEOUT = 50.0  # slightly higher than HTTP timeout

FIRECRAWL_API_URL = "https://api.firecrawl.dev/v2/scrape"

EXCLUDED_TAGS = [
    # ─── Pop‑ups & overlays ──────────────────────────────────────────────
    "#popup",
    ".popup",
    "#c-popup",
    ".c-popup",
    # ─── Social / share dividers ─────────────────────────────────────────
    ".social-divider",
    "#social-divider",
    ".c-social-divider",
    "#c-social-divider",
    ".share",
    "#share",
    ".social-share",
    "#social-share",
    # ─── In‑product helpers / chatbots ───────────────────────────────────
    ".user-assistant",
    "#user-assistant",
    ".c-user-assistant",
    "#c-user-assistant",
    ".chatbot",
    "#chatbot",
    # ─── Cookie / GDPR / subscription banners ───────────────────────────
    ".cookie-banner",
    "#cookie-banner",
    ".cookie-consent",
    "#cookie-consent",
    ".gdpr",
    "#gdpr",
    ".subscribe",
    "#subscribe",
    ".newsletter",
    "#newsletter",
    # ─── Comment sections ───────────────────────────────────────────────
    ".comments",
    "#comments",
    ".comment-section",
    "#comment-section",
    # ─── Iframe sections ────────────────────────────────────────────────
    "iframe",
    ".iframe",
    "#iframe",
    ".c-iframe",
    "#c-iframe",
    # ─── Nav sections ───────────────────────────────────────────────────
    "nav",
    ".nav",
    "#nav",
    "aside",
    ".aside",
    "#aside",
]


class FirecrawlService:
    """Service for handling Firecrawl operations."""

    def __init__(
        self,
        api_key: str = settings.FIRECRAWL_API_KEY,
        mock: bool = settings.MOCK_API,
        worker_ctx: Mapping[str, Any] | None = None,
    ):
        """Initialize the service.

        Args:
            api_key: Firecrawl API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.api_key = api_key
        self.mock = mock
        self.worker_ctx = worker_ctx
        self.headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        self.max_retries = 3
        self.retry_delay = 5
        # Initialize circuit breaker for Firecrawl API protection
        self.circuit_breaker = cast(
            CircuitBreaker,
            (
                worker_ctx.get("firecrawl_circuit")
                if worker_ctx and "firecrawl_circuit" in worker_ctx
                else CircuitBreaker(
                    "firecrawl-api", failure_threshold=5, recovery_timeout=60, timeout=CIRCUIT_BREAKER_TIMEOUT
                )
            ),
        )
        logger.info(f"Initialized FirecrawlService with circuit breaker: {self.circuit_breaker.name}")

    def _get_mock_content(self, url: str) -> dict[str, Any]:
        """Generate mock content for testing.

        Args:
            url: URL to mock scrape

        Returns:
            Dict matching Firecrawl API response format
        """
        timestamp = datetime.now(UTC).isoformat()
        domain = url.split("/")[2]

        mock_content = f"""
        <html>
            <head><title>Mock page for {url}</title></head>
            <body>
                <h1>Mock content for {url}</h1>
                <p>This is mock content for testing purposes.</p>
                <p>Original URL: {url}</p>
                <div class="metadata">
                    <p>Mock scrape timestamp: {timestamp}</p>
                </div>
                <nav>
                    <a href="https://{domain}/about">About</a>
                    <a href="https://{domain}/contact">Contact</a>
                </nav>
            </body>
        </html>
        """

        mock_markdown = f"""
        # Mock content for {url}

        This is mock content for testing purposes.

        Original URL: {url}

        *Mock scrape timestamp: {timestamp}*
        """

        return {
            "success": True,
            "data": {
                "markdown": mock_markdown,
                "html": mock_content,
                "rawHtml": mock_content,
                "screenshot": None,  # Mock doesn't generate screenshots
                "links": [f"https://{domain}/about", f"https://{domain}/contact"],
                "actions": {"screenshots": []},
                "metadata": {
                    "title": f"Mock page for {url}",
                    "description": "This is a mock page for testing purposes",
                    "language": "en",
                    "sourceURL": url,
                    "crawlTimestamp": timestamp,
                    "statusCode": 200,
                    "error": None,
                },
                "llm_extraction": None,
                "warning": None,
            },
        }

    async def _execute_post_request(
        self, request_data: dict[str, Any]
    ) -> httpx.Response:
        """Execute the HTTP POST request to Firecrawl API.

        This method is separated to allow circuit breaker wrapping.

        Args:
            request_data: The request payload to send

        Returns:
            httpx.Response object
        """
        async with httpx.AsyncClient() as client:
            return await client.post(
                FIRECRAWL_API_URL,
                headers=self.headers,
                json=request_data,
                timeout=HTTP_TIMEOUT,
            )

    async def _make_api_request(
        self,
        url: str,
        origin_country: Any | None = None,
        language: Any | None = None,
        retry_count: int = 0,
        use_location: bool = True,
    ) -> dict[str, Any]:
        """Make the actual API request with retry logic.

        Args:
            url: The URL to scrape
            origin_country: ISO country code or CountryEnum object to use for geolocation
            language: Language code or LanguageEnum object to use for the request
            retry_count: Current retry attempt number
            use_location: Whether to include location parameter in the request

        Returns:
            Dict with API response

        Raises:
            Various httpx exceptions that will be caught by the caller
        """
        try:
            # Create request data with base parameters
            request_data = {
                "url": url,
                "formats": ["markdown", "html", "rawHtml"],
                "onlyMainContent": True,
                "excludeTags": EXCLUDED_TAGS,
                "waitFor": 5000,
                "blockAds": True,
                "timeout": 30000,  # 30 seconds
                "proxy": "basic",  # Default proxy type
            }

            parsed_url = urlparse(url)
            tld = parsed_url.netloc.split(".")[-1]  # top-level domain
            if "allianz" in parsed_url.netloc.lower() and "de" in tld:
                request_data["headers"] = {"user-agent": "eCD-Tests"}

            # Add location configuration if country is specified and use_location is True
            if origin_country is not None and use_location:
                # Extract country code - handle enums and string values
                if hasattr(origin_country, "value"):
                    country_code = str(origin_country.value).upper()  # Convert to uppercase string
                else:
                    country_code = str(origin_country).upper()  # Convert to uppercase string

                # Create location object with country code
                location: dict[str, str | list[str]] = {"country": country_code}

                # Add languages array if language is specified
                if language is not None:
                    # Extract language code
                    if hasattr(language, "value"):
                        language_code = str(language.value).lower()  # Convert to lowercase string
                    else:
                        language_code = str(language).lower()  # Convert to lowercase string

                    # Map language and country to proper Accept-Language format
                    # Use simplified format with just one language tag based on the example
                    language_tag = None

                    if language_code == "en":
                        if country_code == "AU":
                            language_tag = "en-AU"
                        elif country_code == "IE":
                            language_tag = "en-IE"
                        else:
                            language_tag = "en-US"
                    elif language_code == "de":
                        if country_code == "CH":
                            language_tag = "de-CH"
                        else:
                            language_tag = "de-DE"
                    elif language_code == "cs":
                        language_tag = "cs-CZ"
                    else:
                        # Default is just the language code
                        language_tag = language_code

                    # Add single language tag to array per example
                    location["languages"] = [language_tag]

                # Add location to the request data
                request_data["location"] = location

                # Use "basic" proxy when using location, as shown in the example
                request_data["proxy"] = "basic"

                logger.info(f"Using location: {location!r} with proxy: {request_data['proxy']}")
            else:
                if not use_location:
                    logger.info("Skipping location parameter due to previous error")
                else:
                    logger.info("No location specified")

            logger.debug(f"Sending request to Firecrawl API: {request_data}")

            # Execute POST request with circuit breaker protection
            response = await self.circuit_breaker.execute(self._execute_post_request, request_data)

            # Log the status code for debugging
            logger.info(f"API response status code: {response.status_code}")

            # Handle 500 Internal Server Error - retry without location parameter
            if response.status_code == 500 and use_location and origin_country is not None:
                logger.error(f"Firecrawl API returned 500 Internal Server Error for {url}")
                logger.error(f"Request payload that caused 500 error: {request_data}")
                logger.info("Retrying request without location parameter")

                # Retry the request without location parameter
                return await self._make_api_request(url, origin_country, language, retry_count, use_location=False)

            # Handle other HTTP errors
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError(f"Invalid response format from Firecrawl API: {type(data)}")

            return data

        except httpx.HTTPStatusError as e:
            # Specifically handle 408 Request Timeout errors
            if e.response.status_code == 408 and retry_count < self.max_retries:
                retry_count += 1
                logger.warning(
                    f"Firecrawl timeout (408) for {url}. Retrying in {self.retry_delay}s... (Attempt {retry_count}/{self.max_retries})"
                )
                await asyncio.sleep(self.retry_delay)
                return await self._make_api_request(url, origin_country, language, retry_count, use_location)
            raise

        except httpx.TimeoutException:
            # Handle client-side timeouts
            if retry_count < self.max_retries:
                retry_count += 1
                logger.warning(
                    f"Firecrawl client timeout for {url}. Retrying in {self.retry_delay}s... (Attempt {retry_count}/{self.max_retries})"
                )
                await asyncio.sleep(self.retry_delay)
                return await self._make_api_request(url, origin_country, language, retry_count, use_location)
            raise

        except Exception as e:
            # Handle circuit breaker open state
            error_str = str(e).lower()
            if "circuit" in error_str and "open" in error_str:
                logger.warning(f"Firecrawl circuit breaker open: {str(e)}")
            raise

    async def scrape_url(
        self, url: str, origin_country: Any | None = None, language: Any | None = None
    ) -> dict[str, Any]:
        """Scrape a URL using Firecrawl API.

        Args:
            url: The URL to scrape
            origin_country: ISO country code or CountryEnum object to use for geolocation
            language: Language code or LanguageEnum object to use for the request

        Returns:
            Dict[str, Any]: Response with structure:
                {
                    'success': bool,
                    'error': Optional[str],
                    'data': Optional[Dict] with keys:
                        - markdown: str
                        - html: str
                        - rawHtml: str
                        - screenshot: Optional[str]
                        - links: List[str]
                        - metadata: Dict
                        - llm_extraction: Optional[Dict]
                        - warning: Optional[str]
                }

            Note: Even in error cases, this method always returns a dict with 'success' and 'error' keys,
            never None.
        """
        try:
            # Format country and language for logging
            country_str = None
            if origin_country:
                if hasattr(origin_country, "value"):
                    country_str = f"{origin_country.name}({origin_country.value})"
                else:
                    country_str = str(origin_country)

            language_str = None
            if language:
                if hasattr(language, "value"):
                    language_str = f"{language.name}({language.value})"
                else:
                    language_str = str(language)

            logger.info(
                f"{'Mock ' if self.mock else ''}scraping URL: {url} "
                f"{f'(country: {country_str})' if country_str else ''} "
                f"{f'(language: {language_str})' if language_str else ''}"
            )

            if self.mock:
                return self._get_mock_content(url)

            if not self.api_key:
                return {"success": False, "error": "Firecrawl API key not configured", "data": None}

            # Make API request with retry logic
            try:
                result = await self._make_api_request(url, origin_country, language)
            except (httpx.TimeoutException, httpx.HTTPStatusError) as e:
                # If we've exhausted all retries, try one last time with stealth proxy and no geolocation
                logger.warning(
                    f"All retries failed for {url}. Trying one final attempt with stealth proxy and no geolocation"
                )

                # Build request data with stealth proxy and no geolocation params
                request_data = {
                    "url": url,
                    "formats": ["markdown", "html", "rawHtml"],
                    "onlyMainContent": True,
                    "excludeTags": EXCLUDED_TAGS,
                    "waitFor": 5000,
                    "blockAds": True,
                    "timeout": 30000,  # 30 seconds
                    "proxy": "stealth",  # Use stealth proxy instead of basic
                }

                logger.info(f"Final attempt using stealth proxy for {url}")

                # Make stealth proxy request with circuit breaker protection
                try:
                    response = await self.circuit_breaker.execute(self._execute_post_request, request_data)
                    response.raise_for_status()
                    result = response.json()
                    logger.info(f"Final stealth proxy attempt succeeded for {url}")
                except Exception as final_e:
                    logger.error(f"Final stealth proxy attempt also failed for {url}: {str(final_e)}")
                    # Re-raise the original exception if final attempt fails
                    raise e

            # Check if result is None (should never happen with proper error handling)
            if result is None:
                return {"success": False, "error": "Empty response from _make_api_request", "data": None}

            # Validate response structure
            if not isinstance(result, dict):
                return {
                    "success": False,
                    "error": f"Invalid response format from Firecrawl API: {type(result)}",
                    "data": None,
                }

            # Check for API-level errors
            if not result.get("success"):
                return {"success": False, "error": result.get("error", f"Firecrawl API error: {result}"), "data": None}

            data = result.get("data", {})

            # Validate required data fields
            required_fields = {"rawHtml", "markdown", "metadata"}
            missing_fields = required_fields - set(data.keys())
            if missing_fields:
                return {
                    "success": False,
                    "error": f"Missing required fields in response: {missing_fields}",
                    "data": None,
                }

            # Ensure HTML content is present
            if not data.get("rawHtml"):
                return {"success": False, "error": "Empty HTML content in response", "data": None}

            # Ensure markdown is cleaned up from zero-width characters
            pattern = r"[\u00ad\u200b\u200c\u200d\u2060]"
            data["markdown"] = re.sub(pattern, "", data["markdown"])
            return {"success": True, "error": None, "data": data}

        except httpx.HTTPStatusError as e:
            logger.error(f"❌ HTTP error scraping {url}: {str(e)}")
            return {"success": False, "error": f"HTTP error {e.response.status_code}: {str(e)}", "data": None}
        except httpx.TimeoutException as e:
            logger.error(f"❌ Timeout scraping {url}: {str(e)}")
            return {"success": False, "error": f"Timeout error: {str(e)}", "data": None}
        except Exception as e:
            logger.error(f"❌ Error scraping {url}: {str(e)}")
            logger.error("Full traceback:", exc_info=True)
            return {"success": False, "error": str(e), "data": None}
