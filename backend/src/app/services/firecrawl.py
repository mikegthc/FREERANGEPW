"""Firecrawl service for handling web scraping."""
import logging
from datetime import datetime, UTC
from typing import Optional, Dict, Any

from firecrawl.firecrawl import FirecrawlApp

from src.app.core.config import settings

logger = logging.getLogger(__name__)

class FirecrawlService:
    """Service for handling Firecrawl operations."""

    def __init__(self, api_key: str = settings.FIRECRAWL_API_KEY, mock: bool = settings.MOCK_API):
        """Initialize the service.
        
        Args:
            api_key: Firecrawl API key
            mock: Whether to use mock data instead of real API calls
        """
        self.api_key = api_key
        self.mock = mock
        if not self.mock:
            self.app = FirecrawlApp(api_key=self.api_key)

    def _get_mock_content(self, url: str) -> Dict[str, str]:
        """Generate mock content for testing.
        
        Args:
            url: URL to mock scrape
            
        Returns:
            Dict containing HTML and markdown content
        """
        mock_content = f"""
        <html>
            <head><title>Mock page for {url}</title></head>
            <body>
                <h1>Mock content for {url}</h1>
                <p>This is mock content for testing purposes.</p>
                <p>Original URL: {url}</p>
            </body>
        </html>
        """
        
        mock_markdown = f"""
        # Mock content for {url}
        
        This is mock content for testing purposes.
        
        Original URL: {url}
        """
        
        return {
            'success': True,
            'data': {
                'html': mock_content,
                'markdown': mock_markdown
            }
        }

    def scrape_url(self, url: str) -> Optional[Dict[str, Any]]:
        """Scrape a URL using Firecrawl or mock data.
        
        Args:
            url: URL to scrape
            
        Returns:
            Dict containing scrape results or None if failed
        """
        try:
            logger.info(f"{'Mock' if self.mock else 'Real'} scraping URL: {url}")
            
            if self.mock:
                result = self._get_mock_content(url)
            else:
                # Log the request parameters
                params = {
                    'formats': ['markdown', 'html']
                }
                logger.info(f"Making request with params: {params}")
                
                result = self.app.scrape_url(url, params=params)
                # Log the full response for debugging
                logger.info(f"Raw API response: {result}")

                # Check if result is a dict and has expected structure
                if not isinstance(result, dict):
                    logger.error(f"❌ Unexpected response type from Firecrawl for {url}: {type(result)}")
                    return None

                # If no 'success' key, treat the result itself as the data
                if 'success' not in result:
                    data = result
                else:
                    if not result.get('success'):
                        error_msg = result.get('error', 'Unknown error')
                        error_details = result.get('details', {})
                        logger.error(f"❌ Firecrawl error for {url}: {error_msg}")
                        if error_details:
                            logger.error(f"Error details: {error_details}")
                        return None
                    data = result.get('data', {})

            # Validate content
            html_content = data.get('html', '')
            markdown_content = data.get('markdown', '')

            if len(html_content) == 0 and len(markdown_content) == 0:
                logger.warning(f"⚠️ No content extracted from {url}")
                return None

            logger.info("✅ Scrape completed successfully!")
            logger.info(f"HTML content length: {len(html_content)}")
            logger.info(f"Markdown content length: {len(markdown_content)}")
            
            # Log metadata if available
            if 'metadata' in data:
                logger.info("Page metadata:")
                logger.info(f"Title: {data['metadata'].get('title', 'N/A')}")
                logger.info(f"Description: {data['metadata'].get('description', 'N/A')}")
                logger.info(f"Language: {data['metadata'].get('language', 'N/A')}")
                logger.info(f"Status code: {data['metadata'].get('statusCode', 'N/A')}")

            return data

        except Exception as e:
            logger.error(f"❌ Error scraping {url}: {str(e)}")
            logger.exception("Full traceback:")  # This will log the full stack trace
            return None 