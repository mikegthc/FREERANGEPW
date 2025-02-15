#!/usr/bin/env python3
"""Test script to verify real SERP API and Firecrawl integration with a single brief."""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC
from typing import Optional, List

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

import httpx
from httpx import AsyncClient
from sqlalchemy import select, delete, func, text
from arq.connections import RedisSettings, create_pool

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
EXPECTED_SERP_RESULTS = 2  # We expect 2 results per query (changed from 5)

# Test Data for German Insurance Market
TEST_TENANT = {
    "name": "Test Insurance AG",
    "description": "Test insurance company for API integration",
    "domain": "testinsurance.de"
}

TEST_PROJECT = {
    "name": "KFZ Insurance SEO",
    "description": "Car insurance product pages optimization",
}

TEST_BRIEF = {
    "title": "KFZ-Versicherung Optimization",
    "description": "SEO optimization for car insurance landing page",
    "status": "draft",
    "priority": 1,
    "focus_keyword": "kfz versicherung vergleich",  # Real German keyword
    "country": "de",  # Germany
    "language": "de"  # German
}

async def cleanup_test_data():
    """Clean up any existing test data."""
    logger.info("Cleaning up existing test data...")
    async with async_session() as session:
        # Get initial counts
        initial_queries = await session.scalar(select(func.count(SerpQuery.id)))
        initial_entries = await session.scalar(select(func.count(SerpEntry.id)))
        initial_pages = await session.scalar(select(func.count(CompetitorPage.id)))
        initial_snapshots = await session.scalar(select(func.count(CompetitorSnapshot.id)))
        initial_briefs = await session.scalar(select(func.count(Brief.id)))
        
        logger.info(f"Initial counts - Briefs: {initial_briefs}, Queries: {initial_queries}, Entries: {initial_entries}, Pages: {initial_pages}, Snapshots: {initial_snapshots}")
        
        # Delete all test data in correct order (respecting foreign key constraints)
        # 1. First delete snapshots and entries (they reference competitor pages)
        await session.execute(delete(CompetitorSnapshot))
        await session.execute(delete(SerpEntry))
        
        # 2. Then delete SERP queries (they reference briefs)
        await session.execute(delete(SerpQuery))
        
        # 3. Delete competitor pages
        await session.execute(delete(CompetitorPage))
        
        # 4. Delete placements (they reference brief_keywords)
        await session.execute(text("DELETE FROM placement"))
        
        # 5. Delete brief_keywords (they reference briefs)
        await session.execute(text("DELETE FROM brief_keyword"))
        
        # 6. Finally delete briefs
        await session.execute(delete(Brief))
        
        await session.commit()
        
        # Verify cleanup
        remaining_briefs = await session.scalar(select(func.count(Brief.id)))
        remaining_snapshots = await session.scalar(select(func.count(CompetitorSnapshot.id)))
        remaining_pages = await session.scalar(select(func.count(CompetitorPage.id)))
        remaining_keywords = await session.scalar(text("SELECT COUNT(*) FROM brief_keyword"))
        
        logger.info(f"Cleanup complete - Remaining: Briefs: {remaining_briefs}, Pages: {remaining_pages}, Snapshots: {remaining_snapshots}, Brief-Keywords: {remaining_keywords}")

async def validate_results(brief_id: int) -> bool:
    """Validate the test results."""
    async with async_session() as session:
        # Get counts for this brief
        serp_query_count = await session.scalar(
            select(func.count(SerpQuery.id))
            .where(SerpQuery.brief_id == brief_id)
        )
        
        if serp_query_count != 1:
            logger.error(f"Expected 1 SERP query, found {serp_query_count}")
            return False
            
        # Get SERP entries
        stmt = select(SerpQuery).where(SerpQuery.brief_id == brief_id)
        serp_query = await session.scalar(stmt)
        
        if not serp_query:
            logger.error("No SERP query found")
            return False
            
        entry_count = await session.scalar(
            select(func.count(SerpEntry.id))
            .where(SerpEntry.serp_query_id == serp_query.id)
        )
        
        if entry_count != EXPECTED_SERP_RESULTS:
            logger.error(f"Expected {EXPECTED_SERP_RESULTS} SERP entries, found {entry_count}")
            return False
            
        # Check snapshots
        entries = await session.execute(
            select(SerpEntry).where(SerpEntry.serp_query_id == serp_query.id)
        )
        entries = entries.scalars().all()
        
        for entry in entries:
            if entry.competitor_page_id:
                snapshot_count = await session.scalar(
                    select(func.count(CompetitorSnapshot.id))
                    .where(
                        CompetitorSnapshot.competitor_page_id == entry.competitor_page_id,
                        CompetitorSnapshot.status == "completed"
                    )
                )
                if snapshot_count != 1:
                    logger.error(f"Expected 1 completed snapshot for competitor page {entry.competitor_page_id}, found {snapshot_count}")
                    return False
        
        logger.info("\n✅ All validation checks passed!")
        logger.info(f"- 1 SERP query created")
        logger.info(f"- {entry_count} SERP entries found")
        logger.info(f"- All competitor pages have exactly 1 completed snapshot")
        return True

async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    response = await client.post(
        f"{BASE_URL}/login/",
        json={
            "email": settings.ADMIN_EMAIL,
            "password": settings.ADMIN_PASSWORD
        }
    )
    response.raise_for_status()
    return response.json()

async def setup_test_environment(client: AsyncClient, token: dict) -> dict:
    """Set up test tenant and project."""
    # Create tenant
    response = await client.post(
        f"{BASE_URL}/seo/tenants",  # Removed trailing slash
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=TEST_TENANT
    )
    response.raise_for_status()
    tenant = response.json()
    logger.info(f"Created tenant: {tenant['name']} (ID: {tenant['id']})")

    # Create project
    TEST_PROJECT["tenant_id"] = tenant["id"]
    response = await client.post(
        f"{BASE_URL}/seo/projects",  # Removed trailing slash
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=TEST_PROJECT
    )
    response.raise_for_status()
    project = response.json()
    logger.info(f"Created project: {project['name']} (ID: {project['id']})")

    return {"tenant": tenant, "project": project}

async def create_and_process_brief(client: AsyncClient, token: dict, project_id: int) -> int:
    """Create and process a brief, returning the brief ID."""
    # Create brief
    TEST_BRIEF["project_id"] = project_id
    response = await client.post(
        f"{BASE_URL}/seo/briefs",  # Removed trailing slash
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=TEST_BRIEF
    )
    response.raise_for_status()
    brief = response.json()
    brief_id = brief["id"]
    logger.info(f"Created brief: {brief['title']} (ID: {brief_id})")

    # Trigger processing
    response = await client.post(
        f"{BASE_URL}/seo/briefs/{brief_id}/process",  # Removed trailing slash
        headers={"Authorization": f"Bearer {token['access_token']}"}
    )
    response.raise_for_status()
    logger.info(f"Triggered brief processing: {response.json()}")
    
    return brief_id

async def monitor_brief_progress(brief_id: int, timeout: int = 300) -> bool:
    """Monitor the progress of brief processing."""
    start_time = asyncio.get_event_loop().time()
    last_status = None
    logged_entries = set()  # Keep track of entries we've already logged
    logged_snapshots = set()  # Keep track of snapshots we've already logged
    
    while (asyncio.get_event_loop().time() - start_time) < timeout:
        async with async_session() as session:
            # Check brief status
            brief = await session.get(Brief, brief_id)
            if brief.status != last_status:
                logger.info(f"Brief status: {brief.status}")
                last_status = brief.status
                
                if brief.status == "failed":
                    logger.error(f"Brief failed: {brief.brief_metadata.get('error', 'Unknown error')}")
                    return False
            
            # Check SERP results
            stmt = select(SerpQuery).where(SerpQuery.brief_id == brief_id)
            result = await session.execute(stmt)
            serp_query = result.scalar_one_or_none()
            
            if serp_query:
                stmt = select(SerpEntry).where(SerpEntry.serp_query_id == serp_query.id)
                result = await session.execute(stmt)
                entries = result.scalars().all()
                
                # Only log entries we haven't seen before
                new_entries = {(entry.rank, entry.url) for entry in entries} - logged_entries
                if new_entries:
                    logger.info(f"\nFound new SERP entries:")
                    for rank, url in sorted(new_entries):  # Sort by rank
                        logger.info(f"Rank {rank}: {url}")
                        logged_entries.add((rank, url))
                
                # Check snapshots for new entries
                for entry in entries:
                    if entry.competitor_page_id and entry.competitor_page_id not in logged_snapshots:
                        stmt = select(CompetitorSnapshot).where(
                            CompetitorSnapshot.competitor_page_id == entry.competitor_page_id,
                            CompetitorSnapshot.is_deleted == False
                        )
                        result = await session.execute(stmt)
                        snapshots = result.scalars().all()
                        
                        if snapshots:
                            for snapshot in snapshots:
                                logger.info(f"  └─ New snapshot for {entry.url}")
                                logger.info(f"    └─ Status: {snapshot.status}")
                                if snapshot.status == "completed":
                                    logger.info(f"      └─ Content length: {len(snapshot.raw_html)} bytes")
                                elif snapshot.status == "error":
                                    logger.info(f"      └─ Error: {snapshot.error_message}")
                            logged_snapshots.add(entry.competitor_page_id)
            
            # Brief is complete when we have SERP results and all snapshots
            if brief.status == "completed" and serp_query and entries:
                # Verify all competitor pages have snapshots
                all_snapshots_done = True
                for entry in entries:
                    if entry.competitor_page_id:
                        stmt = select(CompetitorSnapshot).where(
                            CompetitorSnapshot.competitor_page_id == entry.competitor_page_id,
                            CompetitorSnapshot.status == "completed"
                        )
                        result = await session.execute(stmt)
                        snapshot = result.scalar_one_or_none()
                        if not snapshot:
                            all_snapshots_done = False
                            break
                
                if all_snapshots_done:
                    logger.info("\n✅ Brief processing completed successfully!")
                    logger.info(f"- Found {len(entries)} SERP entries")
                    logger.info(f"- All competitor pages have fresh snapshots")
                    return True
        
        await asyncio.sleep(5)  # Check every 5 seconds
    
    logger.error("❌ Timeout waiting for brief processing")
    return False

async def main():
    """Run the integration test."""
    try:
        # Clean up any existing test data
        await cleanup_test_data()
        
        # Configure client with proper settings
        timeout = httpx.Timeout(
            connect=30.0,
            read=30.0,
            write=30.0,
            pool=30.0
        )
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
        
        async with AsyncClient(
            base_url=BASE_URL,
            timeout=timeout,
            limits=limits,
            follow_redirects=True
        ) as client:
            # Login
            logger.info("Logging in...")
            auth_data = await login(client)
            
            # Setup environment
            logger.info("\nSetting up test environment...")
            env = await setup_test_environment(client, auth_data)
            
            # Create and process brief
            logger.info("\nCreating and processing brief...")
            brief_id = await create_and_process_brief(client, auth_data, env["project"]["id"])
            
            # Monitor progress
            logger.info("\nMonitoring brief progress...")
            if not await monitor_brief_progress(brief_id):
                raise Exception("Test validation failed")
            
    except Exception as e:
        logger.error(f"❌ Test failed: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 