#!/usr/bin/env python
"""
JSON-LD Extraction Test Script

This script tests the structured data extraction functionality across tracked pages and competitor snapshots.
It's designed to help diagnose and validate the JSON-LD extraction process, particularly for edge cases.

Usage:
    poetry run python src/scripts/test_json_ld_extraction.py [--brief-id BRIEF_ID] [--output-file OUTPUT_FILE]

Arguments:
    --brief-id BRIEF_ID       Brief ID to test (default: 11)
    --output-file OUTPUT_FILE Output file for results (default: auto-generated based on date)

Example:
    poetry run python src/scripts/test_json_ld_extraction.py --brief-id 11
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Union, Any

# Add the src directory to the Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.content_analyzer import ContentAnalyzer
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, PageSnapshot
from src.app.models.tracked_page import TrackedPage
from src.app.models.serp import CompetitorPage, CompetitorSnapshot

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

async def get_brief(brief_id: int) -> Brief:
    """
    Get a brief by ID.
    
    Args:
        brief_id: The ID of the brief to retrieve
        
    Returns:
        Brief object if found, None otherwise
    """
    async with async_session() as session:
        result = await session.execute(select(Brief).where(Brief.id == brief_id))
        return result.scalars().first()

async def get_tracked_page_snapshots_for_brief(brief_id: int) -> List[PageSnapshot]:
    """
    Get all tracked page snapshots for a brief.
    
    Args:
        brief_id: The ID of the brief
        
    Returns:
        List of PageSnapshot objects
    """
    async with async_session() as session:
        # First get the tracked pages for this brief
        tracked_pages_query = select(TrackedPage).where(TrackedPage.brief_id == brief_id)
        result = await session.execute(tracked_pages_query)
        tracked_pages = result.scalars().all()
        
        if not tracked_pages:
            return []
            
        # Get the latest snapshot for each tracked page
        snapshots = []
        for page in tracked_pages:
            snapshot_query = select(PageSnapshot).where(
                PageSnapshot.tracked_page_id == page.id
            ).order_by(PageSnapshot.scraped_at.desc()).limit(1)
            
            result = await session.execute(snapshot_query)
            snapshot = result.scalars().first()
            
            if snapshot:
                snapshots.append(snapshot)
                
        return snapshots

async def get_competitor_snapshots_for_brief(brief_id: int) -> List[CompetitorSnapshot]:
    """
    Get all competitor snapshots for a brief.
    
    Args:
        brief_id: The ID of the brief
        
    Returns:
        List of CompetitorSnapshot objects
    """
    async with async_session() as session:
        # First get the competitor page IDs for this brief
        competitor_pages_query = text(
            "SELECT cp.id FROM competitor_pages cp "
            "JOIN brief_competitors bc ON cp.id = bc.competitor_page_id "
            "WHERE bc.brief_id = :brief_id"
        )
        result = await session.execute(competitor_pages_query, {"brief_id": brief_id})
        competitor_page_ids = [row[0] for row in result.all()]
        
        if not competitor_page_ids:
            return []
            
        # Get the latest snapshot for each competitor page with eager loading of competitor_page
        snapshots = []
        for page_id in competitor_page_ids:
            snapshot_query = select(CompetitorSnapshot).where(
                CompetitorSnapshot.competitor_page_id == page_id
            ).options(
                selectinload(CompetitorSnapshot.competitor_page)
            ).order_by(CompetitorSnapshot.scraped_at.desc()).limit(1)
            
            result = await session.execute(snapshot_query)
            snapshot = result.scalars().first()
            
            if snapshot:
                snapshots.append(snapshot)
                
        return snapshots

async def test_json_ld_extraction(snapshot: Union[PageSnapshot, CompetitorSnapshot]) -> Dict[str, Any]:
    """
    Test JSON-LD extraction for a snapshot.
    
    Args:
        snapshot: PageSnapshot or CompetitorSnapshot object
        
    Returns:
        Dictionary with test results
    """
    start_time = time.time()
    
    # Get the URL based on snapshot type
    if isinstance(snapshot, CompetitorSnapshot):
        if not snapshot.competitor_page:
            return {
                "error": "Competitor page not found for snapshot",
                "snapshot_id": snapshot.id,
                "snapshot_type": "competitor"
            }
        url = snapshot.competitor_page.url
    else:  # PageSnapshot
        url = snapshot.url
    
    # Create a ContentAnalyzer instance
    analyzer = ContentAnalyzer(snapshot.raw_html, url)
    
    # Extract structured data
    try:
        structured_data = analyzer.analyze_structured_data()
        
        # Calculate processing time
        processing_time = time.time() - start_time
        
        # Return results
        return {
            "snapshot_id": snapshot.id,
            "snapshot_type": "competitor" if isinstance(snapshot, CompetitorSnapshot) else "tracked",
            "url": url,
            "processing_time_seconds": processing_time,
            "schemas_found": structured_data.get("schemas_found", []),
            "counts": structured_data.get("counts", {}),
            "structured_data": structured_data
        }
    except Exception as e:
        logger.error(f"Error testing JSON-LD extraction for {url}: {str(e)}")
        return {
            "snapshot_id": snapshot.id,
            "snapshot_type": "competitor" if isinstance(snapshot, CompetitorSnapshot) else "tracked",
            "url": url,
            "error": str(e)
        }

async def main(brief_id: int = 11, output_file: str = None):
    """
    Main function to run the test.
    
    Args:
        brief_id: Brief ID to test
        output_file: Output file for results
    """
    # Get the brief
    brief = await get_brief(brief_id)
    if not brief:
        logger.error(f"Brief {brief_id} not found")
        return
        
    logger.info(f"Testing JSON-LD extraction for brief {brief_id}: {brief.title}")
    
    # Get tracked page snapshots
    tracked_snapshots = await get_tracked_page_snapshots_for_brief(brief_id)
    logger.info(f"Found {len(tracked_snapshots)} tracked page snapshots")
    
    # Get competitor snapshots
    competitor_snapshots = await get_competitor_snapshots_for_brief(brief_id)
    logger.info(f"Found {len(competitor_snapshots)} competitor snapshots")
    
    # Test JSON-LD extraction for all snapshots
    results = []
    errors = 0
    
    # Process tracked page snapshots
    for snapshot in tracked_snapshots:
        logger.info(f"Testing snapshot {snapshot.id} for URL: {snapshot.url}")
        result = await test_json_ld_extraction(snapshot)
        results.append(result)
        if "error" in result:
            errors += 1
    
    # Process competitor snapshots
    for snapshot in competitor_snapshots:
        if snapshot.competitor_page:
            logger.info(f"Testing snapshot {snapshot.id} for URL: {snapshot.competitor_page.url}")
            result = await test_json_ld_extraction(snapshot)
            results.append(result)
            if "error" in result:
                errors += 1
    
    # Generate output file name if not provided
    if not output_file:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = f"src/scripts/json_ld_extraction_results_{timestamp}.json"
    
    # Save results to file
    with open(output_file, "w") as f:
        json.dump(results, f, indent=2)
    
    logger.info(f"Test completed with {len(results)} snapshots tested, {errors} errors")
    logger.info(f"Results saved to {output_file}")

if __name__ == "__main__":
    # Parse command line arguments
    parser = argparse.ArgumentParser(description="Test JSON-LD extraction")
    parser.add_argument("--brief-id", type=int, default=11, help="Brief ID to test")
    parser.add_argument("--output-file", type=str, help="Output file for results")
    args = parser.parse_args()
    
    # Run the test
    asyncio.run(main(args.brief_id, args.output_file)) 