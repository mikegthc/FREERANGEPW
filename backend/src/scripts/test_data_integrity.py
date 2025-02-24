#!/usr/bin/env python3
"""Test script to verify data integrity in database tables."""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC, timedelta
from typing import List, Dict, Any, Optional
from collections import defaultdict

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.db.database import async_session, engine
from src.app.models.seo import Brief, BriefSection, Keyword, TrackedPage, PageSnapshot
from src.app.models.serp import (
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpQuery,
    SerpEntry,
    BriefCompetitor
)

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_data_integrity.log')
    ]
)
logger = logging.getLogger(__name__)

class DataIntegrityStats:
    """Track statistics about data integrity checks."""
    def __init__(self):
        self.briefs_checked = 0
        self.briefs_with_errors = 0
        self.serp_queries_checked = 0
        self.serp_entries_checked = 0
        self.competitors_checked = 0
        self.snapshots_checked = 0
        self.headings_checked = 0
        self.errors = defaultdict(list)
        self.start_time = datetime.now(UTC)
    
    def add_error(self, category: str, message: str):
        """Add an error to the tracking."""
        self.errors[category].append(message)
    
    def print_summary(self):
        """Print a summary of the integrity check results."""
        duration = (datetime.now(UTC) - self.start_time).total_seconds()
        
        logger.info("\n=== Data Integrity Check Summary ===")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(f"Briefs Checked: {self.briefs_checked}")
        logger.info(f"Briefs with Errors: {self.briefs_with_errors}")
        logger.info(f"SERP Queries Checked: {self.serp_queries_checked}")
        logger.info(f"SERP Entries Checked: {self.serp_entries_checked}")
        logger.info(f"Competitors Checked: {self.competitors_checked}")
        logger.info(f"Snapshots Checked: {self.snapshots_checked}")
        logger.info(f"Headings Checked: {self.headings_checked}")
        
        if self.errors:
            logger.info("\n=== Errors Found ===")
            for category, messages in self.errors.items():
                logger.info(f"\n{category}:")
                for msg in messages:
                    logger.info(f"  - {msg}")
        else:
            logger.info("\n✅ No errors found!")

async def check_brief_integrity(session: AsyncSession, brief: Brief, stats: DataIntegrityStats) -> None:
    """Check data integrity for a single brief and its related data."""
    stats.briefs_checked += 1
    brief_id = brief.id
    
    # Check required fields
    if not brief.focus_keyword:
        stats.add_error("Brief", f"Brief {brief_id} missing focus keyword")
    if not brief.country:
        stats.add_error("Brief", f"Brief {brief_id} missing country")
    if not brief.language:
        stats.add_error("Brief", f"Brief {brief_id} missing language")
    
    # Get SERP queries with their entries
    stmt = (
        select(SerpQuery)
        .options(joinedload(SerpQuery.serp_entries).joinedload(SerpEntry.competitor_page))
        .where(SerpQuery.brief_id == brief_id)
    )
    result = await session.execute(stmt)
    queries = result.unique().scalars().all()
    
    # Check SERP queries
    for query in queries:
        stats.serp_queries_checked += 1
        
        # Check SERP query integrity
        if query.query != brief.focus_keyword:
            stats.add_error("SERP Query", f"Query mismatch for brief {brief_id}: {query.query} != {brief.focus_keyword}")
        if query.location != brief.country.value:
            stats.add_error("SERP Query", f"Location mismatch for brief {brief_id}: {query.location} != {brief.country.value}")
        
        # Check SERP entries
        rank_set = set()
        for entry in query.serp_entries:
            stats.serp_entries_checked += 1
            
            # Check for duplicate ranks
            if entry.rank in rank_set:
                stats.add_error("SERP Entry", f"Duplicate rank {entry.rank} for query {query.id}")
            rank_set.add(entry.rank)
            
            # Check URL and domain consistency
            if not entry.url:
                stats.add_error("SERP Entry", f"Missing URL for entry {entry.id}")
            elif not entry.domain:
                stats.add_error("SERP Entry", f"Missing domain for entry {entry.id}")
            
            # Check competitor page link if it exists
            if entry.competitor_page_id and not entry.competitor_page:
                stats.add_error("SERP Entry", f"Invalid competitor_page_id {entry.competitor_page_id} for entry {entry.id}")

async def check_competitor_integrity(session: AsyncSession, competitor: CompetitorPage, stats: DataIntegrityStats) -> None:
    """Check data integrity for a competitor page and its related data."""
    stats.competitors_checked += 1
    
    # Check required fields
    if not competitor.url:
        stats.add_error("Competitor", f"Missing URL for competitor {competitor.id}")
    if not competitor.domain:
        stats.add_error("Competitor", f"Missing domain for competitor {competitor.id}")
    
    # Get snapshots with their headings
    stmt = (
        select(CompetitorSnapshot)
        .options(joinedload(CompetitorSnapshot.headings))
        .where(CompetitorSnapshot.competitor_page_id == competitor.id)
    )
    result = await session.execute(stmt)
    snapshots = result.unique().scalars().all()
    
    # Check snapshots
    for snapshot in snapshots:
        stats.snapshots_checked += 1
        
        # Check required fields
        if not snapshot.raw_html:
            stats.add_error("Snapshot", f"Missing raw HTML for snapshot {snapshot.id}")
        if not snapshot.content_hash:
            stats.add_error("Snapshot", f"Missing content hash for snapshot {snapshot.id}")
        if not snapshot.scraped_at:
            stats.add_error("Snapshot", f"Missing scraped_at for snapshot {snapshot.id}")
        
        # Check status consistency
        if snapshot.status not in ["pending", "completed", "failed"]:
            stats.add_error("Snapshot", f"Invalid status '{snapshot.status}' for snapshot {snapshot.id}")
        
        # Check headings
        position_set = set()
        for heading in snapshot.headings:
            stats.headings_checked += 1
            
            # Check required fields
            if not heading.text:
                stats.add_error("Heading", f"Missing text for heading {heading.id}")
            if not (1 <= heading.level <= 6):
                stats.add_error("Heading", f"Invalid heading level {heading.level} for heading {heading.id}")
            
            # Check position uniqueness
            if heading.position in position_set:
                stats.add_error("Heading", f"Duplicate position {heading.position} in snapshot {snapshot.id}")
            position_set.add(heading.position)

async def check_brief_competitor_relationships(session: AsyncSession, brief: Brief, stats: DataIntegrityStats) -> None:
    """Check relationships between briefs and competitors."""
    # Get brief competitors with their pages
    stmt = (
        select(BriefCompetitor)
        .options(joinedload(BriefCompetitor.competitor_page))
        .where(BriefCompetitor.brief_id == brief.id)
    )
    result = await session.execute(stmt)
    relationships = result.unique().scalars().all()
    
    for rel in relationships:
        # Check if competitor exists
        if not rel.competitor_page:
            stats.add_error("Brief-Competitor", f"Invalid competitor_page_id {rel.competitor_page_id} for brief {brief.id}")
            continue
        
        # Check rank consistency if it exists
        if rel.latest_rank is not None:
            if rel.latest_rank < 1:
                stats.add_error("Brief-Competitor", f"Invalid rank {rel.latest_rank} for competitor {rel.competitor_page_id} in brief {brief.id}")
        
        # Check dates
        if rel.last_seen < rel.first_seen:
            stats.add_error("Brief-Competitor", f"last_seen before first_seen for competitor {rel.competitor_page_id} in brief {brief.id}")

async def main():
    """Run data integrity checks on the database."""
    stats = DataIntegrityStats()
    
    try:
        async with async_session() as session:
            # Get all briefs
            stmt = select(Brief)
            result = await session.execute(stmt)
            briefs = result.scalars().all()
            
            # Check each brief
            for brief in briefs:
                await check_brief_integrity(session, brief, stats)
                await check_brief_competitor_relationships(session, brief, stats)
                
                if stats.errors:
                    stats.briefs_with_errors += 1
            
            # Get all competitor pages
            stmt = select(CompetitorPage)
            result = await session.execute(stmt)
            competitors = result.scalars().all()
            
            # Check each competitor
            for competitor in competitors:
                await check_competitor_integrity(session, competitor, stats)
            
            # Print summary
            stats.print_summary()
            
    except Exception as e:
        logger.error(f"Error during data integrity check: {str(e)}")
        raise
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main()) 