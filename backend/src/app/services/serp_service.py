"""Service for handling SERP API interactions."""

import json
import os
from collections.abc import Mapping
from pathlib import Path
from types import TracebackType
from typing import Any, cast

import httpx
from arq.worker import Retry
from loguru import logger
from pydantic import BaseModel, Field, field_validator

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker

# Constants
HTTP_TIMEOUT = (
    90.0  # seconds # TODO: SerpAPI is problematic these days - consider lowering this
)
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

# Get project root directory
PROJECT_ROOT = Path(os.path.abspath(__file__)).parents[4]


class SerpApiRequest(BaseModel):
    """Request model for SERP API requests."""

    query: str = Field(..., min_length=1, max_length=255)
    gl: str = Field(..., min_length=2, max_length=2)  # Country code
    hl: str = Field(..., min_length=2, max_length=5)  # Language code
    location: str = Field(..., min_length=1, max_length=100)  # Location string
    google_domain: str = Field(..., pattern=r"^google\.(com\.[a-z]{2}|co\.[a-z]{2}|[a-z]{2,3})$")
    offset: int = Field(default=0, ge=0)
    num_results: int = Field(default=10, ge=1, le=10)

    @field_validator("gl")
    @classmethod
    def validate_country(cls, v: str) -> str:
        return v.upper()

    @field_validator("hl")
    @classmethod
    def validate_language(cls, v: str) -> str:
        return v.lower()

    @classmethod
    def get_google_domain(cls, country_code: str) -> str:
        """Get the correct Google domain for a country code."""
        country_code = country_code.upper()
        # Special cases for different domain formats
        if country_code == "US":
            return "google.com"
        elif country_code in ["AU", "BR"]:  # .com.XX format
            return f"google.com.{country_code.lower()}"
        elif country_code in ["UK", "IN", "JP", "KR", "NZ"]:  # .co.XX format
            return f"google.co.{country_code.lower()}"
        else:
            return f"google.{country_code.lower()}"

    @classmethod
    def get_location(cls, country_code: str) -> str:
        """Get the location string for a country code."""
        location_ids = {
            "DE": "Germany",
            "CZ": "Czechia",
            "AU": "Australia",
            "CH": "Switzerland",
            "FR": "France",
            "US": "United States",
            "UK": "United Kingdom",
            "ES": "Spain",
            "IT": "Italy",
            "NL": "Netherlands",
            "PL": "Poland",
            "AT": "Austria",
            "IE": "Ireland",
        }
        country_code = country_code.upper()
        return location_ids.get(country_code, "Germany")

    def to_params(self) -> dict[str, Any]:
        """Convert to SERP API parameters."""
        return {
            "q": self.query,
            "gl": self.gl,
            "hl": self.hl,
            "location": self.location,
            "api_key": settings.SERPAPI_KEY,
            "engine": "google_light",
            "google_domain": self.google_domain,
            "start": self.offset,
            "num": self.num_results,
            "no_cache": "true",
        }


class SerpApiResponse(BaseModel):
    """Response model for SERP API."""

    organic_results: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    raw_data: dict[str, Any] | None = None


class SerpApiKeywordRequest(BaseModel):
    """Request model for SERP API requests."""

    query: str = Field(..., min_length=1, max_length=255)
    gl: str = Field(..., min_length=2, max_length=2)  # Country code
    hl: str = Field(..., min_length=2, max_length=5)  # Language code
    google_domain: str = Field(..., pattern=r"^google\.(com\.[a-z]{2}|co\.[a-z]{2}|[a-z]{2,3})$")

    @field_validator("gl")
    @classmethod
    def validate_country(cls, v: str) -> str:
        return v.upper()

    @field_validator("hl")
    @classmethod
    def validate_language(cls, v: str) -> str:
        return v.lower()

    @classmethod
    def get_google_domain(cls, country_code: str) -> str:
        """Get the correct Google domain for a country code."""
        return SerpApiRequest.get_google_domain(country_code)

    def to_params(self) -> dict[str, Any]:
        """Convert to SERP API parameters."""
        return {
            "q": self.query,
            "gl": self.gl,
            "hl": self.hl,
            "api_key": settings.SERPAPI_KEY,
            "engine": "google_autocomplete",
            "google_domain": self.google_domain,
        }


class SerpApiKeywordResponse(BaseModel):
    """Response model for SERP API."""

    keywords: list[str] = Field(default_factory=list)
    error: str | None = None


class SerpService:
    """Service for handling SERP API operations."""

    def __init__(
        self,
        api_key: str = settings.SERPAPI_KEY,
        mock: bool = settings.MOCK_API,
        worker_ctx: Mapping[str, Any] | None = None,
    ):
        """Initialize the service.

        Args:
            api_key: SERP API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.api_key = api_key
        self.mock = mock
        self.worker_ctx = worker_ctx
        self._client: httpx.AsyncClient | None = None
        # Initialize circuit breaker for SerpAPI protection
        self.circuit_breaker = cast(
            CircuitBreaker,
            (
                worker_ctx.get("serp_circuit")
                if worker_ctx and "serp_circuit" in worker_ctx
                else CircuitBreaker("serp-api", failure_threshold=5, recovery_timeout=60, timeout=HTTP_TIMEOUT)
            ),
        )
        logger.info(f"Initialized SerpService with circuit breaker: {self.circuit_breaker.name}")

    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client or use worker's client."""
        if self._client is None:
            if self.worker_ctx and "http_client" in self.worker_ctx:
                self._client = self.worker_ctx["http_client"]
            else:
                self._client = httpx.AsyncClient(
                    timeout=HTTP_TIMEOUT, limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
                )
        return self._client

    async def __aenter__(self) -> "SerpService":
        """Async context manager entry."""
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None:
        """Async context manager exit."""
        await self.close()

    def _get_mock_results(self, request: SerpApiRequest | dict[str, Any]) -> SerpApiResponse:
        """Generate mock SERP results from stored JSON file.

        Args:
            request: Either a SerpApiRequest object or a dictionary of parameters

        Returns:
            SerpApiResponse with mock data from serp.json
        """
        try:
            # Extract num_results from either object or dict
            if isinstance(request, dict):
                num_results = request.get("num", 5)
            else:
                num_results = request.num_results

            # Load mock data from JSON file using absolute path
            mock_file = PROJECT_ROOT / "backend" / "data" / "serp.json"
            logger.info(f"Looking for mock file at: {mock_file}")

            if not mock_file.exists():
                logger.error(f"Mock SERP data file not found at {mock_file}")
                return SerpApiResponse(
                    error=f"Mock data file not found at {mock_file}", organic_results=[], raw_data={}
                )

            with open(mock_file, encoding="utf-8") as f:
                mock_data = json.load(f)

            # Extract organic results and raw data
            organic_results = mock_data.get("organic_results", [])
            if num_results < len(organic_results):
                organic_results = organic_results[:num_results]

            logger.info(f"Successfully loaded mock data with {len(organic_results)} results")
            return SerpApiResponse(organic_results=organic_results, raw_data=mock_data)

        except Exception as e:
            logger.error(f"Error loading mock SERP data: {str(e)}")
            return SerpApiResponse(error=f"Failed to load mock data: {str(e)}", organic_results=[], raw_data={})

    async def search(self, request: SerpApiRequest | dict[str, Any]) -> SerpApiResponse:
        """Perform a SERP search.

        Args:
            request: Either a SerpApiRequest object or a dictionary of parameters

        Returns:
            SerpApiResponse with search results
        """
        try:
            # Handle dictionary input by converting to params directly
            if isinstance(request, dict):
                params = request
                query = params.get("q", "unknown query")
                offset = params.get("start", 0)
                num_results = params.get("num", 10)
                logger.info(
                    f"{'Mock ' if self.mock else ''}performing SERP search for query: {query} (start={offset}, num={num_results})"
                )
            else:
                # It's a SerpApiRequest object
                params = request.to_params()
                logger.info(f"{'Mock ' if self.mock else ''}performing SERP search for query: {request.query}")

                if self.mock:
                    return self._get_mock_results(request)

            # Make API call with circuit breaker protection
            try:
                response = await self.circuit_breaker.execute(
                    self.client.get,
                    "https://serpapi.com/search",
                    params=params,
                    timeout=HTTP_TIMEOUT,
                    follow_redirects=True,
                )
                response.raise_for_status()
            except httpx.TimeoutException as e:
                logger.warning(f"SERP API timeout: {str(e)}")
                raise Retry(RETRY_DELAY)
            except httpx.RequestError as e:
                logger.warning(f"SERP API request error: {str(e)}")
                raise Retry(RETRY_DELAY)
            except Exception as e:
                error_str = str(e).lower()
                if "circuit" in error_str and "open" in error_str:
                    logger.warning(f"SERP API circuit breaker open: {str(e)}")
                    raise Retry(defer=RETRY_DELAY * 2)
                raise

            results = response.json()

            # Handle API errors
            if "error" in results:
                error_text = results["error"]
                # "No results" is not an error — it means we've exhausted available results
                if "hasn't returned any results" in error_text.lower():
                    logger.info(
                        f"SerpAPI returned no results (exhausted): {error_text}"
                    )
                    return SerpApiResponse(organic_results=[], raw_data=results)
                error_msg = f"SERPAPI error: {error_text}"
                logger.error(error_msg)
                if "quota" in error_text.lower():
                    return SerpApiResponse(error=error_msg, raw_data=results)
                raise Retry(RETRY_DELAY)

            # Extract organic results
            organic_results = results.get("organic_results", [])
            if not organic_results and not self.mock:
                logger.warning("No organic results found in SERP response")

            return SerpApiResponse(organic_results=organic_results, raw_data=results)

        except Retry:
            raise
        except httpx.HTTPStatusError as e:
            error_msg = f"SERPAPI HTTP error {e.response.status_code}: {str(e)}"
            logger.error(error_msg)
            if e.response.status_code in {429, 503}:  # Rate limit or service unavailable
                raise Retry(RETRY_DELAY)
            return SerpApiResponse(error=error_msg)

        except Exception as e:
            error_msg = f"Unexpected error in SERP search: {str(e)}"
            logger.error(error_msg)
            return SerpApiResponse(error=error_msg)

    def _get_mock_keywords(self, request: SerpApiKeywordRequest) -> SerpApiKeywordResponse:
        """Generate mock SERP results from stored JSON file.

        Args:
            request: SERP API keyword request

        Returns:
            SERP API keyword response with organic results or error
        """
        return SerpApiKeywordResponse(keywords=["mock_keyword1", "mock_keyword2", "mock_keyword3"], error=None)

    async def get_google_autocomplete_suggestions(self, request: SerpApiKeywordRequest) -> SerpApiKeywordResponse:
        """Get autocomplete suggestions for a query."""
        try:
            logger.info(f"{'Mock ' if self.mock else ''}getting autocomplete suggestions for query: {request.query}")

            if self.mock:
                return self._get_mock_keywords(request)

            # Make API call with circuit breaker protection
            try:
                response = await self.circuit_breaker.execute(
                    self.client.get,
                    "https://serpapi.com/search",
                    params=request.to_params(),
                    timeout=HTTP_TIMEOUT,
                    follow_redirects=True,
                )
                response.raise_for_status()
            except httpx.TimeoutException as e:
                logger.warning(f"SERP API timeout: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            except httpx.RequestError as e:
                logger.warning(f"SERP API request error: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            except Exception as e:
                error_str = str(e).lower()
                if "circuit" in error_str and "open" in error_str:
                    logger.warning(f"SERP API circuit breaker open: {str(e)}")
                    raise Retry(defer=RETRY_DELAY * 2)
                raise

            results = response.json()

            if "error" in results:
                error_msg = f"SERPAPI error: {results['error']}"
                logger.error(error_msg)
                if "quota" in results["error"].lower():
                    return SerpApiKeywordResponse(error=error_msg)
                raise Retry(defer=RETRY_DELAY)

            keywords = [r["value"] for r in results["suggestions"]]
            if not keywords:
                logger.warning("No keywords found")

            return SerpApiKeywordResponse(keywords=keywords)

        except Retry:
            raise
        except httpx.HTTPStatusError as e:
            error_msg = f"SERPAPI HTTP error {e.response.status_code}: {str(e)}"
            logger.error(error_msg)
            if e.response.status_code in {429, 503}:  # Rate limit or service unavailable
                raise Retry(defer=RETRY_DELAY)
            return SerpApiKeywordResponse(error=error_msg)

        except Exception as e:
            error_msg = f"Unexpected error in SERP search: {str(e)}"
            logger.error(error_msg)
            return SerpApiKeywordResponse(error=error_msg)

    async def close(self) -> None:
        """Close the HTTP client if we own it."""
        if self._client and self.worker_ctx is None:
            await self._client.aclose()
        self._client = None
