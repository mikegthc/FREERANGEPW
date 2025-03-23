#!/usr/bin/env python3
"""Script to clean up processed data while preserving Brief, BriefSection, and user data."""
import asyncio
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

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
    """Clean up all generated data while preserving Brief, BriefSection, and user management data."""
    async with async_session() as session:
        async with session.begin():
            # Delete everything except Brief, BriefSection, users, and tenants
            # Order matters due to foreign key constraints
            
            print("Deleting CompetitorSnapshotKeyword records...")
            await session.execute(delete(CompetitorSnapshotKeyword))
            
            print("Deleting Placement records...")
            await session.execute(delete(Placement))
            
            # PERFORMANCE METRICS
            print("Deleting PerformanceMetrics records...")
            await session.execute(delete(PerformanceMetrics))

            print("Deleting BriefKeyword records...")
            await session.execute(delete(BriefKeyword))
            
            print("Deleting SnapshotHeading records...")
            await session.execute(delete(SnapshotHeading))
            
            print("Deleting PageSnapshot records...")
            await session.execute(delete(PageSnapshot))
            
            print("Deleting PerformanceMetrics records...")
            await session.execute(delete(PerformanceMetrics))
            
            print("Deleting Keyword records...")
            await session.execute(delete(Keyword))
            
            print("Deleting CompetitorHeading records...")
            await session.execute(delete(CompetitorHeading))
            
            print("Deleting CompetitorSnapshot records...")
            await session.execute(delete(CompetitorSnapshot))
            
            print("Deleting SerpEntry records...")
            await session.execute(delete(SerpEntry))
            
            print("Deleting BriefCompetitor records...")
            await session.execute(delete(BriefCompetitor))
            
            print("Deleting CompetitorPage records...")
            await session.execute(delete(CompetitorPage))
            
            print("Deleting SerpQuery records...")
            await session.execute(delete(SerpQuery))
            
            print("Deleting TrackedPage records...")
            await session.execute(delete(TrackedPage))
            
            print("Database cleaned successfully! Brief, BriefSection, and user management data preserved.")

if __name__ == "__main__":
    asyncio.run(cleanup_database()) 