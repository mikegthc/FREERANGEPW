#!/usr/bin/env python3
"""Script to check competitor snapshots in the database."""
import asyncio
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.db.database import async_session
from app.models.serp import CompetitorSnapshot, CompetitorPage
from sqlalchemy import select

async def check_snapshots():
    """Check the latest competitor snapshots."""
    async with async_session() as session:
        # Get latest snapshots
        stmt = select(CompetitorSnapshot, CompetitorPage).join(
            CompetitorPage,
            CompetitorSnapshot.competitor_page_id == CompetitorPage.id
        ).order_by(CompetitorSnapshot.id.desc()).limit(5)
        
        result = await session.execute(stmt)
        rows = result.all()
        
        print("\nLatest 5 snapshots:")
        print("-" * 80)
        for snapshot, page in rows:
            print(f"Snapshot ID: {snapshot.id}")
            print(f"Competitor Page ID: {snapshot.competitor_page_id}")
            print(f"URL: {page.url}")
            print(f"Status: {snapshot.status}")
            print(f"Created At: {snapshot.created_at}")
            print(f"Has Content: {'Yes' if snapshot.raw_html else 'No'}")
            print("-" * 80)

if __name__ == "__main__":
    asyncio.run(check_snapshots()) 