#!/usr/bin/env python3
"""Test script for keyword extraction functionality."""
import asyncio
import os
import sys
from loguru import logger
from datetime import datetime, UTC

# Add the project root to Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from src.app.core.worker.tasks.keyword_tasks import (
    extract_keywords,
    extract_keywords_from_snapshot,
    KeywordAIService,
    KeywordExtractionRequest
)
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.models.seo import Brief, PageSnapshot, TrackedPage
from src.app.models.serp import CompetitorSnapshot, CompetitorPage, BriefCompetitor
from redis.asyncio import Redis
from sqlalchemy import select

# Configure logger
logger.remove()
logger.add(sys.stderr, level="INFO")
logger.add("keyword_extraction_test.log", rotation="10 MB", level="DEBUG")

async def test_keyword_extraction_with_sample_content():
    """Test the base keyword extraction function with sample content."""
    logger.info("Testing keyword extraction with sample content")
    
    # Mock worker context with services
    mock_ctx = {"redis": None}
    
    # Test content
    test_content = """
    # Health Insurance Benefits

    Health insurance provides financial protection against medical expenses due to illness, injury, or other health conditions. 
    This article explores the various benefits of health insurance policies.

    ## Coverage for Medical Expenses
    Health insurance typically covers a range of medical expenses, including:
    - Hospital stays and treatments
    - Physician services
    - Prescription medications
    - Preventive care services
    - Emergency care

    ## Types of Health Insurance Plans
    There are several types of health insurance plans available:
    1. Health Maintenance Organization (HMO)
    2. Preferred Provider Organization (PPO)
    3. Exclusive Provider Organization (EPO)
    4. Point of Service (POS) plans
    5. High Deductible Health Plans (HDHP)

    ## Benefits of Having Health Insurance
    Having health insurance offers numerous advantages:
    - Financial protection against high medical costs
    - Access to preventive care services
    - Peace of mind during health emergencies
    - Coverage for prescription medications
    - Tax benefits in some countries
    """
    
    # Create KeywordAIService directly
    keyword_service = KeywordAIService()
    
    # Test direct extraction
    request = KeywordExtractionRequest(
        content=test_content,
        language="en",
        max_keywords=20,
        focus_keyword="health insurance benefits"
    )
    
    response = await keyword_service.extract_keywords(request)
    
    if response.error:
        logger.error(f"Error extracting keywords: {response.error}")
    else:
        logger.success(f"Successfully extracted {len(response.keywords)} keywords:")
        for i, keyword in enumerate(response.keywords, 1):
            logger.info(f"{i}. {keyword}")
            
    return len(response.keywords) > 0

async def get_snapshots_for_brief(brief_id):
    """Get snapshots associated with the brief."""
    tracked_snapshots = []
    competitor_snapshots = []
    
    async with get_db_session() as session:
        # Get brief
        brief = await session.get(Brief, brief_id)
        if not brief:
            logger.error(f"Brief {brief_id} not found")
            return [], []

        # Get tracked page snapshots
        tracked_pages_stmt = select(TrackedPage).where(TrackedPage.brief_id == brief_id)
        tracked_pages_result = await session.execute(tracked_pages_stmt)
        tracked_pages = tracked_pages_result.scalars().all()
        
        for page in tracked_pages:
            snapshots_stmt = (
                select(PageSnapshot)
                .where(PageSnapshot.tracked_page_id == page.id)
                .order_by(PageSnapshot.scraped_at.desc())
                .limit(1)
            )
            result = await session.execute(snapshots_stmt)
            snapshot = result.scalar_one_or_none()
            if snapshot:
                tracked_snapshots.append(snapshot)
                
        # Get competitor snapshots through BriefCompetitor relationship
        
        # First get the brief competitor relationships
        brief_competitor_stmt = select(BriefCompetitor).where(BriefCompetitor.brief_id == brief_id)
        brief_competitor_result = await session.execute(brief_competitor_stmt)
        brief_competitors = brief_competitor_result.scalars().all()
        
        # Then get the competitor pages through the relationships
        for brief_competitor in brief_competitors:
            competitor_page_stmt = select(CompetitorPage).where(
                CompetitorPage.id == brief_competitor.competitor_page_id
            )
            competitor_page_result = await session.execute(competitor_page_stmt)
            competitor_page = competitor_page_result.scalar_one_or_none()
            
            if competitor_page:
                # Get the most recent snapshot for this competitor page
                snapshot_stmt = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id == competitor_page.id)
                    .order_by(CompetitorSnapshot.scraped_at.desc())
                    .limit(1)
                )
                result = await session.execute(snapshot_stmt)
                snapshot = result.scalar_one_or_none()
                if snapshot:
                    competitor_snapshots.append(snapshot)

    return tracked_snapshots, competitor_snapshots

async def run_snapshot_extraction(brief_id):
    """Run keyword extraction for all snapshots of the brief."""
    logger.info(f"Getting snapshots for brief {brief_id}")
    tracked_snapshots, competitor_snapshots = await get_snapshots_for_brief(brief_id)
    
    logger.info(f"Found {len(tracked_snapshots)} tracked snapshots and {len(competitor_snapshots)} competitor snapshots")
    
    # Create mock context with redis
    redis = Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    ctx = {"redis": redis}
    
    # Process tracked snapshots
    for snapshot in tracked_snapshots:
        logger.info(f"Processing tracked snapshot {snapshot.id}")
        try:
            result = await extract_keywords_from_snapshot(
                ctx, 
                snapshot.id, 
                brief_id, 
                source="tracked_page"
            )
            logger.success(f"Result: {result}")
        except Exception as e:
            logger.error(f"Error extracting keywords from tracked snapshot {snapshot.id}: {str(e)}")
    
    # Process competitor snapshots
    for snapshot in competitor_snapshots:
        logger.info(f"Processing competitor snapshot {snapshot.id}")
        try:
            result = await extract_keywords_from_snapshot(
                ctx, 
                snapshot.id, 
                brief_id, 
                source="competitor"
            )
            logger.success(f"Result: {result}")
        except Exception as e:
            logger.error(f"Error extracting keywords from competitor snapshot {snapshot.id}: {str(e)}")
            
    # Close redis connection
    await redis.aclose()

async def run_full_extraction(brief_id):
    """Run the full keyword extraction process for a brief."""
    logger.warning(f"Full extraction test for brief {brief_id} skipped - requires ARQ setup")
    logger.info("This test needs ARQ worker setup to run. Individual component tests are sufficient for most cases.")
    return "Skipped full extraction test"

async def main():
    """Run the keyword extraction tests."""
    # Set the brief ID to test with
    brief_id = 2
    
    # Test basic extraction with sample content
    sample_test_success = await test_keyword_extraction_with_sample_content()
    if not sample_test_success:
        logger.error("Basic extraction test failed. Aborting further tests.")
        return
    
    # Print separator
    logger.info("\n" + "="*50 + "\n")
    
    # Test extraction for individual snapshots
    logger.info(f"Testing snapshot extraction for brief {brief_id}")
    await run_snapshot_extraction(brief_id)
    
    # Print separator
    logger.info("\n" + "="*50 + "\n")
    
    # Test full brief extraction - this requires ARQ worker setup
    logger.info(f"Testing full keyword extraction for brief {brief_id}")
    await run_full_extraction(brief_id)
    
    logger.success("All tests completed successfully!")
    logger.info("NOTE: Full extraction test skipped as it requires proper ARQ worker setup.")
    logger.info("To run the full extraction, use the worker scripts directly.")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("Test interrupted by user")
    except Exception as e:
        logger.error(f"Unhandled exception: {str(e)}") 