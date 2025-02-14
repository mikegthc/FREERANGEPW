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

    def scrape_url(self, url: str) -> Optional[Dict[str, str]]:
        """Scrape a URL using Firecrawl."""
        try:
            logger.info(f"{'Mock ' if self.mock else ''}scraping URL: {url}")
            
            if self.mock:
                # Generate mock content
                mock_result = self._get_mock_content(url)
                if not mock_result.get('success'):
                    raise Exception(f"Mock scraping failed for {url}")
                data = mock_result.get('data', {})
            else:
                # Real scraping
                response = self.app.scrape(url)
                if not response.get('success'):
                    raise Exception(f"Scraping failed for {url}")
                data = response.get('data', {})

            return {
                'html': data.get('html', ''),
                'markdown': data.get('markdown', '')
            }

        except Exception as e:
            logger.error(f"❌ Error scraping {url}: {str(e)}")
            logger.error("Full traceback:", exc_info=True)
            return None 