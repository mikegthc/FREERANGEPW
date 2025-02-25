#!/usr/bin/env python
"""
Script to truncate all tables related to briefs without removing the briefs themselves.
This allows for reprocessing briefs with a clean slate.
"""

import asyncio
import sys
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Import the async session from your application
from src.app.core.db.database import async_session

# Tables to truncate, in order of dependencies (children first, then parents)
TABLES_TO_TRUNCATE = [
    # Keyword-related tables
    "competitor_snapshot_keywords",
    "brief_keyword",
    
    # Heading-related tables
    "competitor_headings",
    "snapshot_heading",
    
    # Placement-related tables
    "placement",
    
    # Snapshot-related tables
    "competitor_snapshots",
    "page_snapshot",
    
    # SERP-related tables
    "serp_entry",
    "serp_query",
    
    # Competitor-related tables
    "brief_competitors",
    "competitor_pages",
    
    # Brief section tables
    "brief_sections",
    
    # Performance metrics
    "performance_metrics",
]

# Tables to reset sequence for
SEQUENCES_TO_RESET = [
    "competitor_snapshot_keywords_id_seq",
    "brief_keyword_id_seq",
    "competitor_headings_id_seq",
    "snapshot_heading_id_seq",
    "placement_id_seq",
    "competitor_snapshots_id_seq",
    "page_snapshot_id_seq",
    "serp_entry_id_seq",
    "serp_query_id_seq",
    "brief_competitors_id_seq",
    "competitor_pages_id_seq",
    "brief_sections_id_seq",
    "performance_metrics_id_seq",
]

# Tables to update status for
TABLES_TO_UPDATE = [
    {"table": "brief", "column": "status", "value": "draft"},
    {"table": "brief", "column": "brief_metadata", "value": "'{}'::jsonb"},
]

async def truncate_tables():
    """Truncate all tables related to briefs."""
    async with async_session() as session:
        async with session.begin():
            # Disable foreign key constraints temporarily
            await session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
            
            # Truncate tables
            for table in TABLES_TO_TRUNCATE:
                print(f"Truncating table: {table}")
                await session.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
            
            # Reset sequences
            for sequence in SEQUENCES_TO_RESET:
                print(f"Resetting sequence: {sequence}")
                await session.execute(text(f"ALTER SEQUENCE {sequence} RESTART WITH 1"))
            
            # Update brief status
            for update in TABLES_TO_UPDATE:
                print(f"Updating {update['table']}.{update['column']} to {update['value']}")
                await session.execute(
                    text(f"UPDATE {update['table']} SET {update['column']} = {update['value']}")
                )
            
            # Re-enable foreign key constraints
            await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            
            print("All tables truncated successfully!")

async def truncate_for_specific_brief(brief_id: int):
    """Truncate data related to a specific brief."""
    async with async_session() as session:
        async with session.begin():
            # Disable foreign key constraints temporarily
            await session.execute(text("SET CONSTRAINTS ALL DEFERRED"))
            
            # Delete related data for specific brief
            print(f"Deleting data for brief ID: {brief_id}")
            
            # Delete brief_keyword entries
            await session.execute(
                text(f"DELETE FROM brief_keyword WHERE brief_id = {brief_id}")
            )
            
            # Delete brief_sections
            await session.execute(
                text(f"DELETE FROM brief_sections WHERE brief_id = {brief_id}")
            )
            
            # Get tracked pages for this brief
            result = await session.execute(
                text(f"SELECT id FROM tracked_pages WHERE brief_id = {brief_id}")
            )
            tracked_page_ids = [row[0] for row in result.fetchall()]
            
            # Delete snapshot_heading and page_snapshot for tracked pages
            for tp_id in tracked_page_ids:
                # Get snapshot IDs
                result = await session.execute(
                    text(f"SELECT id FROM page_snapshot WHERE tracked_page_id = {tp_id}")
                )
                snapshot_ids = [row[0] for row in result.fetchall()]
                
                # Delete headings
                for s_id in snapshot_ids:
                    await session.execute(
                        text(f"DELETE FROM snapshot_heading WHERE snapshot_id = {s_id}")
                    )
                
                # Delete snapshots
                await session.execute(
                    text(f"DELETE FROM page_snapshot WHERE tracked_page_id = {tp_id}")
                )
                
                # Delete placements
                await session.execute(
                    text(f"DELETE FROM placement WHERE tracked_page_id = {tp_id}")
                )
                
                # Delete performance metrics
                await session.execute(
                    text(f"DELETE FROM performance_metrics WHERE tracked_page_id = {tp_id}")
                )
            
            # Delete SERP-related data
            # Get SERP query IDs
            result = await session.execute(
                text(f"SELECT id FROM serp_query WHERE brief_id = {brief_id}")
            )
            serp_query_ids = [row[0] for row in result.fetchall()]
            
            # Delete SERP entries
            for sq_id in serp_query_ids:
                await session.execute(
                    text(f"DELETE FROM serp_entry WHERE serp_query_id = {sq_id}")
                )
            
            # Delete SERP queries
            await session.execute(
                text(f"DELETE FROM serp_query WHERE brief_id = {brief_id}")
            )
            
            # Get competitor IDs
            result = await session.execute(
                text(f"SELECT competitor_page_id FROM brief_competitors WHERE brief_id = {brief_id}")
            )
            competitor_ids = [row[0] for row in result.fetchall()]
            
            # Delete brief_competitors
            await session.execute(
                text(f"DELETE FROM brief_competitors WHERE brief_id = {brief_id}")
            )
            
            # For each competitor, delete snapshots and headings if not used by other briefs
            for comp_id in competitor_ids:
                # Check if competitor is used by other briefs
                result = await session.execute(
                    text(f"SELECT COUNT(*) FROM brief_competitors WHERE competitor_page_id = {comp_id}")
                )
                count = result.scalar()
                
                if count == 0:
                    # Get snapshot IDs
                    result = await session.execute(
                        text(f"SELECT id FROM competitor_snapshots WHERE competitor_page_id = {comp_id}")
                    )
                    snapshot_ids = [row[0] for row in result.fetchall()]
                    
                    # Delete headings and keywords
                    for s_id in snapshot_ids:
                        await session.execute(
                            text(f"DELETE FROM competitor_headings WHERE competitor_snapshot_id = {s_id}")
                        )
                        await session.execute(
                            text(f"DELETE FROM competitor_snapshot_keywords WHERE competitor_snapshot_id = {s_id}")
                        )
                    
                    # Delete snapshots
                    await session.execute(
                        text(f"DELETE FROM competitor_snapshots WHERE competitor_page_id = {comp_id}")
                    )
                    
                    # Delete competitor page
                    await session.execute(
                        text(f"DELETE FROM competitor_pages WHERE id = {comp_id}")
                    )
            
            # Reset brief status
            await session.execute(
                text(f"UPDATE brief SET status = 'draft', brief_metadata = '{{}}'::jsonb WHERE id = {brief_id}")
            )
            
            # Re-enable foreign key constraints
            await session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            
            print(f"All data for brief ID {brief_id} deleted successfully!")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        # If brief ID is provided, truncate only for that brief
        brief_id = int(sys.argv[1])
        print(f"Truncating data for brief ID: {brief_id}")
        asyncio.run(truncate_for_specific_brief(brief_id))
    else:
        # Otherwise truncate all tables
        print("Truncating all brief-related tables...")
        asyncio.run(truncate_tables()) 