"""Service for handling SERP API interactions."""
import logging
from typing import Optional, Dict, Any, List
import json
import httpx
from pydantic import BaseModel, Field, field_validator
from arq.worker import Retry

from src.app.core.config import settings
from src.app.models.seo import Brief

logger = logging.getLogger(__name__)

# Constants
HTTP_TIMEOUT = 30.0  # seconds
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

class SerpApiRequest(BaseModel):
    """Request model for SERP API requests."""
    query: str = Field(..., min_length=1, max_length=255)
    gl: str = Field(..., min_length=2, max_length=2)  # Country code
    hl: str = Field(..., min_length=2, max_length=5)  # Language code
    google_domain: str = Field(..., pattern=r'^google\.[a-z]{2,3}$')
    num_results: int = Field(default=5, ge=1, le=100)
    
    @field_validator('gl')
    @classmethod
    def validate_country(cls, v: str) -> str:
        return v.upper()
    
    @field_validator('hl')
    @classmethod
    def validate_language(cls, v: str) -> str:
        return v.lower()
    
    def to_params(self) -> Dict[str, Any]:
        """Convert to SERP API parameters."""
        return {
            "q": self.query,
            "gl": self.gl,
            "hl": self.hl,
            "api_key": settings.SERPAPI_KEY,
            "engine": "google",
            "google_domain": self.google_domain,
            "num": self.num_results
        }

class SerpApiResponse(BaseModel):
    """Response model for SERP API."""
    organic_results: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = None

class SerpService:
    """Service for handling SERP API operations."""

    def __init__(self, api_key: str = settings.SERPAPI_KEY, mock: bool = settings.MOCK_API, worker_ctx: Optional[Dict[str, Any]] = None):
        """Initialize the service.
        
        Args:
            api_key: SERP API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.api_key = api_key
        self.mock = mock
        self.worker_ctx = worker_ctx
        self._client = None
        
    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client or use worker's client."""
        if self._client is None:
            if self.worker_ctx and 'http_client' in self.worker_ctx:
                self._client = self.worker_ctx['http_client']
            else:
                self._client = httpx.AsyncClient(
                    timeout=HTTP_TIMEOUT,
                    limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
                )
        return self._client

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
        
    def _get_mock_results(self, request: SerpApiRequest) -> SerpApiResponse:
        """Generate mock SERP results for testing.
        
        Args:
            request: SERP API request
            
        Returns:
            SerpApiResponse with mock data
        """
        mock_results = [
            {
                "position": 1,
                "title": "Mock Result 1",
                "link": f"https://mock1.example.com/{request.query}",
                "snippet": "This is a mock search result about " + request.query,
                "displayed_link": "mock1.example.com"
            },
            {
                "position": 2,
                "title": "Mock Result 2",
                "link": f"https://mock2.example.com/{request.query}",
                "snippet": "Another mock result about " + request.query,
                "displayed_link": "mock2.example.com"
            }
        ]
        
        return SerpApiResponse(organic_results=mock_results)

    async def search(self, request: SerpApiRequest) -> SerpApiResponse:
        """Perform a SERP search.
        
        Args:
            request: SERP API request
            
        Returns:
            SerpApiResponse with search results or error
            
        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}performing SERP search for query: {request.query}")
            
            if self.mock:
                return self._get_mock_results(request)
            
            # Make API call
            try:
                response = await self.client.get(
                    'https://serpapi.com/search',
                    params=request.to_params(),
                    timeout=HTTP_TIMEOUT,
                    follow_redirects=True
                )
                response.raise_for_status()
            except httpx.TimeoutException as e:
                logger.warning(f"SERP API timeout: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            except httpx.RequestError as e:
                logger.warning(f"SERP API request error: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            
            results = response.json()
            
            if "error" in results:
                error_msg = f"SERPAPI error: {results['error']}"
                logger.error(error_msg)
                if "quota" in results['error'].lower():
                    return SerpApiResponse(error=error_msg)
                raise Retry(defer=RETRY_DELAY)
            
            organic_results = results.get("organic_results", [])
            if not organic_results:
                logger.warning("No organic results found")
                
            return SerpApiResponse(organic_results=organic_results)

        except Retry:
            raise
        except httpx.HTTPStatusError as e:
            error_msg = f"SERPAPI HTTP error {e.response.status_code}: {str(e)}"
            logger.error(error_msg)
            if e.response.status_code in {429, 503}:  # Rate limit or service unavailable
                raise Retry(defer=RETRY_DELAY)
            return SerpApiResponse(error=error_msg)
            
        except Exception as e:
            error_msg = f"Unexpected error in SERP search: {str(e)}"
            logger.error(error_msg)
            return SerpApiResponse(error=error_msg)
            
    async def close(self):
        """Close the HTTP client if we own it."""
        if self._client and self.worker_ctx is None:
            await self._client.aclose()
        self._client = None 