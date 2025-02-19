#!/usr/bin/env python3
"""Script to check brief sections in the database."""
import asyncio
import sys
import json
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from app.core.db.database import async_session
from app.models.seo import Brief, BriefSection
from sqlalchemy import select

async def check_brief_sections():
    """Check the brief sections, particularly keyword analysis."""
    async with async_session() as session:
        # Get latest briefs with their sections
        stmt = select(Brief, BriefSection).join(
            BriefSection,
            Brief.id == BriefSection.brief_id
        ).where(
            BriefSection.name == "keyword_analysis"
        ).order_by(Brief.id.desc()).limit(5)
        
        result = await session.execute(stmt)
        rows = result.all()
        
        print("\nLatest 5 briefs with keyword analysis:")
        print("-" * 80)
        for brief, section in rows:
            print(f"Brief ID: {brief.id}")
            print(f"Section ID: {section.id}")
            print(f"Focus Keyword: {brief.focus_keyword}")
            print(f"Brief Status: {brief.status}")
            print("Content:")
            try:
                if isinstance(section.content, str):
                    content = json.loads(section.content)
                else:
                    content = section.content
                print(json.dumps(content, indent=2))
            except Exception as e:
                print(f"Error parsing content: {e}")
                print(f"Raw content: {section.content}")
            print("-" * 80)

if __name__ == "__main__":
    asyncio.run(check_brief_sections()) 