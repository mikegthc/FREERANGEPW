#!/usr/bin/env python3
"""Script to check database record counts."""
import asyncio
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from sqlalchemy import select, func
from src.app.core.db.database import async_session
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot

async def check_counts():
    """Check record counts in database."""
    async with async_session() as session:
        # Get counts
        serp_queries = await session.scalar(select(func.count(SerpQuery.id)))
        serp_entries = await session.scalar(select(func.count(SerpEntry.id)))
        competitor_pages = await session.scalar(select(func.count(CompetitorPage.id)))
        snapshots = await session.scalar(select(func.count(CompetitorSnapshot.id)))
        
        # Print results
        print("\nDatabase Record Counts:")
        print("----------------------")
        print(f"SERP Queries: {serp_queries}")
        print(f"SERP Entries: {serp_entries}")
        print(f"Competitor Pages: {competitor_pages}")
        print(f"Snapshots: {snapshots}")

if __name__ == "__main__":
    asyncio.run(check_counts()) 