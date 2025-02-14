#!/usr/bin/env python3
"""Test script to validate Firecrawl async crawl functionality."""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient
from sqlalchemy import select

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.serp import CompetitorPage, CompetitorSnapshot
from src.app.services.firecrawl import FirecrawlService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Test URLs - mix of different types of pages
TEST_URLS = [
    "https://forum.djangoproject.com/t/static-path-with-s3/28696/9"  # Python.org
]

async def save_crawl_result(url: str, result: dict):
    """Save crawl result to database."""
    async with async_session() as session:
        async with session.begin():
            # Create or get competitor page
            stmt = select(CompetitorPage).where(CompetitorPage.url == url)
            result_competitor = await session.execute(stmt)
            competitor = result_competitor.scalar_one_or_none()
            
            if not competitor:
                competitor = CompetitorPage(
                    url=url,
                    domain=url.split('/')[2],
                    is_active=True,
                    page_metadata={
                        "crawl_type": "mock" if settings.MOCK_API else "real",
                        "crawled_at": datetime.now(UTC).isoformat()
                    }
                )
                session.add(competitor)
                await session.flush()
            
            # Create snapshot
            now = datetime.now(UTC)
            snapshot = CompetitorSnapshot(
                competitor_page_id=competitor.id,
                scraped_at=now,
                raw_html=result.get('html', ''),
                markdown_content=result.get('markdown', ''),
                content_hash=str(hash(result.get('html', ''))),
                status="completed",
                error_message=None,
                created_at=now,
                updated_at=now,
                is_deleted=False
            )
            session.add(snapshot)
            
            logger.info(f"✅ Saved crawl result for {url}")

async def main():
    """Main test function."""
    logger.info(f"\n{'='*50}\nStarting Firecrawl Test\n{'='*50}")
    logger.info(f"MOCK_API = {settings.MOCK_API}")
    
    # Initialize Firecrawl service
    firecrawl = FirecrawlService()
    
    mock_snapshots = 0
    real_snapshots = 0
    
    # Test each URL
    for url in TEST_URLS:
        logger.info(f"\n{'-'*50}\nTesting URL: {url}")
        
        # Try to scrape the URL
        result = firecrawl.scrape_url(url)
        
        if result:
            html_content = result.get('html', '')
            markdown_content = result.get('markdown', '')
            
            logger.info("✅ Scrape completed successfully!")
            logger.info(f"HTML content length: {len(html_content)}")
            logger.info(f"Markdown content preview (first 200 chars):")
            logger.info(markdown_content[:200] if markdown_content else "No markdown content")
            
            # Save the result
            await save_crawl_result(url, result)
            
            if settings.MOCK_API:
                mock_snapshots += 1
            else:
                real_snapshots += 1
                
            logger.info(f"✅ Result saved to database for {url}")
        else:
            logger.error(f"❌ Failed to scrape {url}")
    
    logger.info(f"\n{'='*50}\nTest Summary\n{'='*50}")
    logger.info(f"Mock snapshots created: {mock_snapshots}")
    logger.info(f"Real snapshots created: {real_snapshots}")
    logger.info(f"Total snapshots: {mock_snapshots + real_snapshots}")

if __name__ == "__main__":
    asyncio.run(main()) 