"""Firecrawl service for handling web scraping."""
import logging
from datetime import datetime, UTC
from typing import Optional, Dict, Any
import httpx

from src.app.core.config import settings

logger = logging.getLogger(__name__)

FIRECRAWL_API_URL = "https://api.firecrawl.dev/v1/scrape"

class FirecrawlService:
    """Service for handling Firecrawl operations."""

    def __init__(self, api_key: str = settings.FIRECRAWL_API_KEY, mock: bool = settings.MOCK_API, worker_ctx: Optional[Dict[str, Any]] = None):
        """Initialize the service.
        
        Args:
            api_key: Firecrawl API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.api_key = api_key
        self.mock = mock
        self.worker_ctx = worker_ctx
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def _get_mock_content(self, url: str) -> Dict[str, Any]:
        """Generate mock content for testing.
        
        Args:
            url: URL to mock scrape
            
        Returns:
            Dict matching Firecrawl API response format
        """
        timestamp = datetime.now(UTC).isoformat()
        domain = url.split('/')[2]
        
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
            'success': True,
            'data': {
                'markdown': mock_markdown,
                'html': mock_content,
                'rawHtml': mock_content,
                'screenshot': None,  # Mock doesn't generate screenshots
                'links': [
                    f"https://{domain}/about",
                    f"https://{domain}/contact"
                ],
                'actions': {
                    'screenshots': []
                },
                'metadata': {
                    'title': f"Mock page for {url}",
                    'description': "This is a mock page for testing purposes",
                    'language': "en",
                    'sourceURL': url,
                    'crawlTimestamp': timestamp,
                    'statusCode': 200,
                    'error': None
                },
                'llm_extraction': None,
                'warning': None
            }
        }

    async def scrape_url(self, url: str) -> Dict[str, Any]:
        """Scrape a URL using Firecrawl API.
        
        Args:
            url: The URL to scrape
            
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
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}scraping URL: {url}")
            
            if self.mock:
                return self._get_mock_content(url)
            
            if not self.api_key:
                return {
                    'success': False,
                    'error': "Firecrawl API key not configured",
                    'data': None
                }
            
            # Real API call
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    FIRECRAWL_API_URL,
                    headers=self.headers,
                    json={
                        "url": url,
                        "formats": ["markdown", "html", "rawHtml", "links"],
                        "onlyMainContent": True,
                        "blockAds": True,
                        "timeout": 30000  # 30 seconds
                    },
                    timeout=35.0  # Give slightly more time than the scrape timeout
                )
                
                response.raise_for_status()
                result = response.json()
                
                # Validate response structure
                if not isinstance(result, dict):
                    return {
                        'success': False,
                        'error': f"Invalid response format from Firecrawl API: {type(result)}",
                        'data': None
                    }
                
                # Check for API-level errors
                if not result.get('success'):
                    return {
                        'success': False,
                        'error': result.get('error', f"Firecrawl API error: {result}"),
                        'data': None
                    }
                
                data = result.get('data', {})
                
                # Validate required data fields
                required_fields = {'rawHtml', 'markdown', 'links', 'metadata'}
                missing_fields = required_fields - set(data.keys())
                if missing_fields:
                    return {
                        'success': False,
                        'error': f"Missing required fields in response: {missing_fields}",
                        'data': None
                    }
                
                # Ensure HTML content is present
                if not data.get('rawHtml'):
                    return {
                        'success': False,
                        'error': "Empty HTML content in response",
                        'data': None
                    }
                
                return {
                    'success': True,
                    'error': None,
                    'data': data
                }

        except httpx.HTTPStatusError as e:
            logger.error(f"❌ HTTP error scraping {url}: {str(e)}")
            return {
                'success': False,
                'error': f"HTTP error {e.response.status_code}: {str(e)}",
                'data': None
            }
        except httpx.TimeoutException as e:
            logger.error(f"❌ Timeout scraping {url}: {str(e)}")
            return {
                'success': False,
                'error': f"Timeout error: {str(e)}",
                'data': None
            }
        except Exception as e:
            logger.error(f"❌ Error scraping {url}: {str(e)}")
            logger.error("Full traceback:", exc_info=True)
            return {
                'success': False,
                'error': str(e),
                'data': None
            } 