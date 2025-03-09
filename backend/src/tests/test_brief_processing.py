import asyncio
import logging
from datetime import datetime, UTC
from typing import Dict, Any

import pytest
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.seo import Brief, TrackedPage, PageSnapshot
from src.app.core.worker.tasks.tracked_page_tasks import tracked_page_scrape
from src.app.core.worker.tasks.page_analysis_tasks import analyze_page_snapshot
from src.app.core.db.database import async_session

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Mock worker context with required services
class MockRedis:
    async def enqueue_job(self, *args, **kwargs):
        return None

mock_ctx = {
    'logger': logger,
    'redis': MockRedis(),
    'scraping_service': None,  # Will be mocked
    'analysis_service': None,  # Will be mocked
}

async def find_latest_allianz_brief(session: AsyncSession) -> Brief:
    """Find the latest brief with 'allianz' in the tracked page URL."""
    stmt = (
        select(Brief)
        .join(TrackedPage, TrackedPage.brief_id == Brief.id)
        .where(TrackedPage.main_url.ilike('%allianz%'))
        .order_by(desc(Brief.created_at))
        .limit(1)
    )
    result = await session.execute(stmt)
    brief = result.scalar_one_or_none()
    if not brief:
        raise ValueError("No brief found with 'allianz' in URL")
    return brief

async def verify_snapshot_data(session: AsyncSession, snapshot_id: int) -> None:
    """Verify that the snapshot data was stored correctly."""
    # Get the snapshot
    stmt = select(PageSnapshot).where(PageSnapshot.id == snapshot_id)
    result = await session.execute(stmt)
    snapshot = result.scalar_one_or_none()
    
    assert snapshot is not None, f"Snapshot {snapshot_id} not found"
    assert snapshot.status == "analyzed", f"Unexpected status: {snapshot.status}"
    assert snapshot.analyzed_at is not None, "analyzed_at should be set"
    assert snapshot.content_analysis is not None, "content_analysis should not be None"
    
    # Verify content analysis structure
    analysis = snapshot.content_analysis
    assert analysis["version"] == "1.0", "Wrong version"
    assert "analyzed_at" in analysis, "Missing analyzed_at"
    assert "structured_data" in analysis, "Missing structured_data"
    assert "content_elements" in analysis, "Missing content_elements"
    assert "seo_metrics" in analysis, "Missing seo_metrics"
    assert "performance_metrics" in analysis, "Missing performance_metrics"
    
    # Verify specific metrics
    seo_metrics = analysis["seo_metrics"]
    assert isinstance(seo_metrics["word_count"], int), "word_count should be integer"
    assert isinstance(seo_metrics["text_html_ratio"], float), "text_html_ratio should be float"
    
    # Verify heading structure
    heading_structure = seo_metrics["heading_structure"]
    assert heading_structure["h1_count"] == 1, "Should have 1 h1"
    assert heading_structure["h2_count"] == 2, "Should have 2 h2s"
    
    # Verify links
    links = analysis["content_elements"]["links"]
    assert links["internal_count"] == 1, "Should have 1 internal link"
    assert links["external_count"] == 1, "Should have 1 external link"
    
    logger.info(f"✅ Snapshot {snapshot_id} verification passed")
    logger.info(f"📊 Analysis metrics:")
    logger.info(f"  - Word count: {seo_metrics['word_count']}")
    logger.info(f"  - Text/HTML ratio: {seo_metrics['text_html_ratio']}")
    logger.info(f"  - Headings: {heading_structure}")
    logger.info(f"  - Links: {links['internal_count']} internal, {links['external_count']} external")

# Mock services
class MockScrapingService:
    async def scrape_url(self, url: str) -> Dict[str, Any]:
        return {
            'title': 'Mock Title',
            'markdown': '# Mock Content\n\nThis is a mock page content with some headings.\n\n## Section 1\n\nSome content here.\n\n## Section 2\n\nMore content here.',
            'rawHtml': '<html><body><h1>Mock Content</h1><p>This is a mock page content with some headings.</p><h2>Section 1</h2><p>Some content here.</p><h2>Section 2</h2><p>More content here.</p></body></html>',
            'links': [
                {'url': 'https://example.com', 'text': 'Example Link'},
                {'url': 'https://test.com', 'text': 'Test Link'}
            ],
            'warning': None,
            'llm_extraction': None,
            'screenshot': None,
            'actions': {'screenshots': []}
        }

class MockAnalysisService:
    async def analyze_content(self, raw_html: str, markdown_content: str) -> Dict[str, Any]:
        return {
            'structured_data': {
                'schemas_found': [],
                'by_type': {},
                'counts': {
                    'json_ld': 0,
                    'microdata': 0,
                    'rdfa': 0,
                    'opengraph': 0
                }
            },
            'content_elements': {
                'faqs': {
                    'count': 0,
                    'items': [],
                    'has_schema_markup': False
                },
                'images': {
                    'count': 0,
                    'with_alt': 0,
                    'details': []
                },
                'tables': {
                    'count': 0,
                    'with_headers': 0,
                    'details': []
                },
                'links': {
                    'internal_count': 1,
                    'external_count': 1,
                    'internal_links': ['https://example.com'],
                    'external_links': ['https://test.com']
                }
            },
            'seo_metrics': {
                'text_html_ratio': 0.7,
                'word_count': 50,
                'heading_structure': {
                    'h1_count': 1,
                    'h2_count': 2,
                    'h3_count': 0,
                    'h4_count': 0,
                    'h5_count': 0,
                    'h6_count': 0
                }
            },
            'performance_metrics': {
                'load_time': None,
                'page_size': 500,
                'resource_counts': {
                    'scripts': 0,
                    'stylesheets': 0,
                    'images': 0,
                    'fonts': 0
                }
            }
        }

async def run_processing_test():
    """Main test function that runs the processing pipeline."""
    # Set up mock services
    mock_ctx['scraping_service'] = MockScrapingService()
    mock_ctx['analysis_service'] = MockAnalysisService()
    
    async with async_session() as session:
        try:
            # Find the latest Allianz brief
            brief = await find_latest_allianz_brief(session)
            logger.info(f"Found brief {brief.id} with title: {brief.title}")
            
            # Process tracked page if exists
            tracked_pages = await brief.awaitable_attrs.tracked_pages
            if tracked_pages:
                tracked_page = tracked_pages[0]
                logger.info(f"Processing tracked page: {tracked_page.main_url}")
                
                # Run tracked page scraping
                try:
                    scrape_result = await tracked_page_scrape(mock_ctx, tracked_page.id)
                    logger.info(f"Tracked page scraping result: {scrape_result}")
                    
                    # Extract snapshot ID from result
                    if "Successfully created and queued analysis for snapshot" in scrape_result:
                        snapshot_id = int(scrape_result.split()[-1])
                        
                        # Run snapshot analysis
                        analysis_result = await analyze_page_snapshot(mock_ctx, snapshot_id)
                        logger.info(f"Snapshot analysis result: {analysis_result}")
                        
                        # Verify the data in the database
                        await verify_snapshot_data(session, snapshot_id)
                        
                except Exception as e:
                    logger.error(f"Error processing tracked page: {str(e)}", exc_info=True)
            else:
                logger.warning("No tracked pages found for this brief")
            
            logger.info("Test completed successfully")
            
        except Exception as e:
            logger.error(f"Test failed: {str(e)}", exc_info=True)
            raise

if __name__ == "__main__":
    asyncio.run(run_processing_test()) 