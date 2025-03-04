#!/usr/bin/env python3
"""Test script to validate Firecrawl async crawl functionality."""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC
import json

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
    "https://forum.djangoproject.com/t/static-path-with-s3/28696/9",  # Forum page
    "https://www.python.org/about/",  # Static page
]

def validate_firecrawl_response(result: dict, is_mock: bool) -> bool:
    """Validate the structure of a Firecrawl response."""
    if not isinstance(result, dict):
        logger.error(f"❌ Result is not a dictionary: {type(result)}")
        return False
        
    # Check top-level keys
    required_keys = {'success', 'data'}
    missing_keys = required_keys - set(result.keys())
    if missing_keys:
        logger.error(f"❌ Missing required keys: {missing_keys}")
        return False
        
    if not result['success']:
        logger.error(f"❌ Response indicates failure: {result.get('error', 'No error message')}")
        return False
        
    # Check data structure
    data = result['data']
    required_data_keys = {'markdown', 'html', 'rawHtml', 'links', 'metadata'}
    optional_data_keys = {'screenshot', 'actions', 'llm_extraction', 'warning'}
    
    missing_data_keys = required_data_keys - set(data.keys())
    if missing_data_keys:
        logger.error(f"❌ Missing required data keys: {missing_data_keys}")
        return False
        
    # Log optional keys that are present
    present_optional_keys = optional_data_keys & set(data.keys())
    if present_optional_keys:
        logger.info(f"Optional keys present: {present_optional_keys}")
        
    # Validate content
    if not data['html'] or not data['markdown']:
        logger.error("❌ Missing HTML or markdown content")
        return False
        
    # Validate metadata
    metadata = data['metadata']
    required_metadata_keys = {
        'title', 'description', 'language', 'sourceURL',
        'statusCode'
    }
    optional_metadata_keys = {'error'}
    
    missing_metadata_keys = required_metadata_keys - set(metadata.keys())
    if missing_metadata_keys:
        logger.error(f"❌ Missing required metadata keys: {missing_metadata_keys}")
        return False
        
    logger.info("✅ Response structure validation passed")
    return True

async def test_firecrawl(mock: bool = True) -> tuple[int, int]:
    """Test Firecrawl functionality with given mock setting.
    
    Returns:
        tuple[int, int]: (successful_scrapes, failed_scrapes)
    """
    logger.info(f"\n{'='*50}\nTesting Firecrawl with mock={mock}\n{'='*50}")
    
    # Initialize Firecrawl service with specific mock setting
    firecrawl = FirecrawlService(mock=mock)
    logger.info(f"FirecrawlService initialized with mock={firecrawl.mock}")
    
    successful_scrapes = 0
    failed_scrapes = 0
    
    # Test each URL
    for url in TEST_URLS:
        logger.info(f"\n{'-'*50}\nTesting URL: {url}")
        
        try:
            # Try to scrape the URL
            logger.info("Calling scrape_url...")
            result = await firecrawl.scrape_url(url)
            
            # Log raw result for debugging
            logger.info(f"Raw result keys: {result.keys() if result else None}")
            
            # Validate response structure
            if result and validate_firecrawl_response(result, mock):
                successful_scrapes += 1
                logger.info("✅ Scrape completed successfully!")
                
                # Log some content details
                data = result['data']
                logger.info(f"HTML content length: {len(data['html'])}")
                logger.info(f"Number of links found: {len(data['links'])}")
                logger.info(f"Title: {data['metadata']['title']}")
                
                # Save to database for verification
                await save_crawl_result(url, result['data'])
                logger.info(f"✅ Result saved to database for {url}")
            else:
                failed_scrapes += 1
                logger.error(f"❌ Failed to validate response for {url}")
                
        except Exception as e:
            failed_scrapes += 1
            logger.error(f"❌ Error processing {url}: {str(e)}")
            logger.error("Traceback:", exc_info=True)
    
    return successful_scrapes, failed_scrapes

async def save_crawl_result(url: str, data: dict):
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
                        "title": data['metadata']['title'],
                        "description": data['metadata']['description'],
                        "language": data['metadata']['language'],
                        "status_code": data['metadata']['statusCode'],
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
                raw_html=data['rawHtml'],
                markdown_content=data['markdown'],
                content_hash=str(hash(data['rawHtml'])),
                status="completed",
                error_message=None,
                page_metadata={
                    "links": data['links'],
                    "warnings": data.get('warning'),
                    "llm_extraction": data.get('llm_extraction'),
                    "screenshot": data.get('screenshot'),
                    "additional_screenshots": data.get('actions', {}).get('screenshots', [])
                },
                created_at=now,
                updated_at=now,
                is_deleted=False
            )
            session.add(snapshot)
            
            logger.info(f"✅ Saved crawl result for {url}")

async def main():
    """Main test function that runs both mock and real tests."""
    logger.info(f"\n{'='*50}\nStarting Firecrawl Test Suite\n{'='*50}")
    
    # Test with mock
    mock_success, mock_failed = await test_firecrawl(mock=True)
    
    # Test with real API
    real_success, real_failed = await test_firecrawl(mock=False)
    
    # Print summary
    logger.info(f"\n{'='*50}\nTest Summary\n{'='*50}")
    logger.info("Mock API Tests:")
    logger.info(f"✅ Successful: {mock_success}")
    logger.info(f"❌ Failed: {mock_failed}")
    logger.info("\nReal API Tests:")
    logger.info(f"✅ Successful: {real_success}")
    logger.info(f"❌ Failed: {real_failed}")
    
    total_success = mock_success + real_success
    total_failed = mock_failed + real_failed
    logger.info(f"\nTotal Tests: {total_success + total_failed}")
    logger.info(f"Total Success Rate: {(total_success/(total_success + total_failed))*100:.1f}%")

if __name__ == "__main__":
    asyncio.run(main()) 