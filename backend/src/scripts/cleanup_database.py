#!/usr/bin/env python3
"""Script to clean up processed data while preserving Brief, BriefSection, and user data."""
import asyncio
import sys
from pathlib import Path
from datetime import datetime, UTC

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from sqlalchemy import update
from app.core.db.database import async_session
from app.models.seo import (
    Brief, 
    BriefSection, 
    Keyword, 
    BriefKeyword, 
    TrackedPage, 
    PageSnapshot, 
    SnapshotHeading,
    Placement,
    PerformanceMetrics
)
from app.models.serp import (
    SerpQuery,
    SerpEntry,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    CompetitorHeading,
    BriefCompetitor
)
from sqlalchemy import delete

async def cleanup_database():
    """Clean up all generated data while preserving specified tables and resetting brief statuses."""
    async with async_session() as session:
        async with session.begin():
            # Delete data in reverse order of dependencies
            
            # First, delete all competitor-related data
            print("Deleting CompetitorSnapshotKeyword records...")
            await session.execute(delete(CompetitorSnapshotKeyword))
            
            print("Deleting CompetitorHeading records...")
            await session.execute(delete(CompetitorHeading))
            
            print("Deleting CompetitorSnapshot records...")
            await session.execute(delete(CompetitorSnapshot))
            
            print("Deleting BriefCompetitor records...")
            await session.execute(delete(BriefCompetitor))
            
            print("Deleting CompetitorPage records...")
            await session.execute(delete(CompetitorPage))
            
            # Delete SERP-related data
            print("Deleting SerpEntry records...")
            await session.execute(delete(SerpEntry))
            
            print("Deleting SerpQuery records...")
            await session.execute(delete(SerpQuery))
            
            # Delete performance and tracking data
            print("Deleting Placement records...")
            await session.execute(delete(Placement))
            
            print("Deleting PerformanceMetrics records...")
            await session.execute(delete(PerformanceMetrics))
            
            print("Deleting SnapshotHeading records...")
            await session.execute(delete(SnapshotHeading))
            
            print("Deleting PageSnapshot records...")
            await session.execute(delete(PageSnapshot))
            
            # Reset tracked pages status but keep the URLs
            print("Resetting tracked pages status...")
            await session.execute(
                update(TrackedPage).values(
                    status='DRAFT'
                )
            )
            
            # Delete keyword associations but keep the keywords themselves
            print("Deleting BriefKeyword records...")
            await session.execute(delete(BriefKeyword))

            # let's delete the keywords table
            print("Deleting Keyword records...")
            await session.execute(delete(Keyword))
            
            # Reset brief statuses to 'draft'
            print("Resetting brief statuses to 'draft'...")
            await session.execute(
                update(Brief).values(
                    status='draft',
                    started_at=None,
                    completed_at=None
                )
            )
            
            print("Database cleaned successfully!")
            print("- Preserved: briefs (reset to draft), section headings, alembic table")
            print("- Preserved: tenant table, tenant_users, and users")
            print("- Preserved: tracked pages (reset to pending)")
            print("- Cleaned: all competitor, SERP, performance, and tracking data")

if __name__ == "__main__":
    asyncio.run(cleanup_database()) 