#!/usr/bin/env python3
import sys
import os
import logging
import asyncio
from pathlib import Path
from datetime import datetime, UTC
from bs4 import BeautifulSoup
from sqlalchemy import select

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.db.database import async_session
from src.app.models.serp import CompetitorSnapshot, CompetitorHeading

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/test_heading_extraction.log')
    ]
)
logger = logging.getLogger(__name__)

async def extract_headings_from_snapshot_test(snapshot_id: int) -> str:
    """
    Test function to extract headings from a competitor page snapshot.
    This is a simplified version of the ARQ task for testing purposes.
    
    Args:
        snapshot_id: ID of the CompetitorSnapshot to process
    
    Returns:
        str: Success/error message
    """
    try:
        async with async_session() as session:
            async with session.begin():
                # Get the snapshot
                snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                if not snapshot:
                    raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                
                if not snapshot.raw_html:
                    raise ValueError(f"No HTML content found in snapshot {snapshot_id}")
                
                # Parse HTML with BeautifulSoup
                soup = BeautifulSoup(snapshot.raw_html, 'html.parser')
                
                # Find all heading tags (h1-h6)
                headings = []
                position = 0
                for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
                    # Skip empty headings
                    text = tag.get_text(strip=True)
                    if not text:
                        continue
                        
                    # Get heading level from tag name (h1 -> 1, h2 -> 2, etc.)
                    level = int(tag.name[1])
                    
                    # Create heading record
                    heading = CompetitorHeading(
                        competitor_snapshot_id=snapshot_id,
                        level=level,
                        text=text[:255],  # Truncate to fit in String column
                        position=position
                    )
                    session.add(heading)
                    headings.append(heading)
                    position += 1
                
                # Update snapshot metadata
                snapshot.page_metadata = {
                    **(snapshot.page_metadata or {}),
                    "heading_extraction_timestamp": datetime.now(UTC).isoformat(),
                    "heading_count": len(headings)
                }
                
                await session.commit()
                logger.info(f"Successfully extracted {len(headings)} headings from snapshot {snapshot_id}")
                
                # Print extracted headings for verification
                logger.info("Extracted headings:")
                for heading in headings:
                    logger.info(f"H{heading.level}: {heading.text} (position: {heading.position})")
                
                return f"Successfully extracted {len(headings)} headings from snapshot {snapshot_id}"
                
    except Exception as e:
        logger.error(f"Error in heading extraction for snapshot {snapshot_id}: {str(e)}")
        raise

async def get_latest_snapshots(limit: int = 5) -> list[int]:
    """Get the IDs of the latest snapshots with HTML content."""
    async with async_session() as session:
        stmt = (
            select(CompetitorSnapshot.id)
            .where(
                CompetitorSnapshot.raw_html != "",
                CompetitorSnapshot.status == "completed"
            )
            .order_by(CompetitorSnapshot.created_at.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return [row[0] for row in result.all()]

async def main():
    """Main test function."""
    try:
        # Get latest snapshots
        snapshot_ids = await get_latest_snapshots(5)
        if not snapshot_ids:
            logger.error("No suitable snapshots found for testing")
            return
        
        logger.info(f"Found {len(snapshot_ids)} snapshots to test")
        
        # Test heading extraction on each snapshot
        for snapshot_id in snapshot_ids:
            try:
                logger.info(f"\nTesting heading extraction for snapshot {snapshot_id}")
                result = await extract_headings_from_snapshot_test(snapshot_id)
                logger.info(f"Test result: {result}")
            except Exception as e:
                logger.error(f"Test failed for snapshot {snapshot_id}: {str(e)}")
                continue
        
    except Exception as e:
        logger.error(f"Test script failed: {str(e)}")

if __name__ == "__main__":
    asyncio.run(main()) 