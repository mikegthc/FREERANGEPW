#!/usr/bin/env python3
"""Script to clean up all briefs and related data from the database."""
import asyncio
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.db.database import async_session
from app.models.seo import Brief, BriefSection, Keyword, BriefKeyword
from app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot, CompetitorSnapshotKeyword
from sqlalchemy import delete

async def cleanup_database():
    """Clean up all briefs and related data."""
    async with async_session() as session:
        async with session.begin():
            # Delete in order to respect foreign key constraints
            await session.execute(delete(CompetitorSnapshotKeyword))
            await session.execute(delete(BriefKeyword))
            await session.execute(delete(Keyword))
            await session.execute(delete(CompetitorSnapshot))
            await session.execute(delete(SerpEntry))
            await session.execute(delete(CompetitorPage))
            await session.execute(delete(SerpQuery))
            await session.execute(delete(BriefSection))
            await session.execute(delete(Brief))
            
            print("Database cleaned successfully!")

if __name__ == "__main__":
    asyncio.run(cleanup_database()) 