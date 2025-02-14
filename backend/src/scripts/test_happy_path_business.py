#!/usr/bin/env python3
"""Test script to demonstrate the SERP search business flow with stress testing."""
import asyncio
import logging
import sys
import os
import random
from pathlib import Path
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, HTTPError
from sqlalchemy import select, func
from arq.connections import RedisSettings, create_pool
import httpx
import json

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_happy_path.log')
    ]
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Test Data
TEST_TENANT = {
    "name": "Digital Insurance Co",
    "description": "Insurance company focusing on digital transformation",
    "domain": "digitalinsurance.example.com"
}

TEST_PROJECT = {
    "name": "Insurance Products SEO",
    "description": "Main insurance product pages optimization",
    "tenant_id": None  # Will be set during test
}

TEST_PAGE = {
    "main_url": "https://digitalinsurance.example.com/autoversicherung",
    "language": "de",  # German language
    "page_type": "PRODUCT",
    "status": "ACTIVE",
    "title": "Autoversicherung - Beste Tarife Online",
    "description": "Finden Sie die beste Autoversicherung zu günstigen Preisen. Vergleichen Sie jetzt!",
    "kpi_data": {
        "traffic": 5000,
        "conversion_rate": 3.2
    }
}

TEST_BRIEF = {
    "title": "Car Insurance Page Optimization - German Market",
    "description": "Comprehensive SEO optimization plan for car insurance page in Germany",
    "status": "draft",
    "priority": 1,
    "project_id": None,  # Will be set during test
    "focus_keyword": "autoversicherung online vergleich",  # German keyword for "car insurance comparison online"
    "country": "de",  # Germany (lowercase)
    "language": "de"  # German (lowercase)
}

# Add more test briefs for stress testing
STRESS_TEST_BRIEFS = [
    {
        "title": f"Car Insurance Page Optimization - Market {i}",
        "description": f"SEO optimization plan for car insurance page in market {i}",
        "status": "draft",
        "priority": i % 3 + 1,  # Mix of priorities
        "project_id": None,
        "focus_keyword": f"autoversicherung online vergleich {i}",
        "country": "de",
        "language": "de"
    }
    for i in range(1, 11)  # Create 10 test briefs
]

# Add error test cases
ERROR_TEST_CASES = [
    {
        "title": "Invalid Brief - Empty Keyword",
        "description": "This brief should fail due to empty keyword",
        "status": "draft",
        "priority": 1,
        "project_id": None,
        "focus_keyword": "",
        "country": "de",
        "language": "de"
    },
    {
        "title": "Invalid Brief - Invalid Country",
        "description": "This brief should fail due to invalid country",
        "status": "draft",
        "priority": 1,
        "project_id": None,
        "focus_keyword": "test keyword",
        "country": "xx",  # Invalid country code
        "language": "de"
    }
]

class TestStats:
    """Track test statistics."""
    def __init__(self):
        self.briefs_created = 0
        self.briefs_processed = 0
        self.serp_queries_completed = 0
        self.competitor_pages_found = 0
        self.competitor_pages_scraped = 0
        self.errors_caught = 0
        self.start_time = datetime.now(UTC)
    
    def print_summary(self):
        duration = (datetime.now(UTC) - self.start_time).total_seconds()
        logger.info("\n=== Test Summary ===")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(f"Briefs Created: {self.briefs_created}")
        logger.info(f"Briefs Processed: {self.briefs_processed}")
        logger.info(f"SERP Queries Completed: {self.serp_queries_completed}")
        logger.info(f"Competitor Pages Found: {self.competitor_pages_found}")
        logger.info(f"Competitor Pages Scraped: {self.competitor_pages_scraped}")
        logger.info(f"Errors Caught: {self.errors_caught}")
        logger.info(f"Average Time per Brief: {duration/self.briefs_processed:.2f} seconds")

async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    response = await client.post(
        f"{BASE_URL}/login/",  # Note the trailing slash
        json={
            "email": settings.ADMIN_EMAIL,
            "password": settings.ADMIN_PASSWORD
        }
    )
    response.raise_for_status()
    return response.json()

async def verify_entity(client: AsyncClient, token: dict, endpoint: str, entity_id: int) -> bool:
    """Verify that an entity exists and is accessible."""
    try:
        response = await client.get(
            f"{BASE_URL}/{endpoint}/{entity_id}",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"Failed to verify entity at {endpoint}/{entity_id}: {e}")
        return False

async def create_tenant(client: AsyncClient, token: dict, tenant_data: dict) -> dict:
    """Create a new tenant."""
    response = await client.post(
        f"{BASE_URL}/seo/tenants",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=tenant_data,
    )
    response.raise_for_status()
    tenant = response.json()
    
    if not await verify_entity(client, token, "seo/tenants", tenant["id"]):
        raise RuntimeError(f"Failed to verify tenant {tenant['id']}")
    
    return tenant

async def create_project(client: AsyncClient, token: dict, project_data: dict) -> dict:
    """Create a new project."""
    response = await client.post(
        f"{BASE_URL}/seo/projects",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=project_data,
    )
    response.raise_for_status()
    project = response.json()
    
    if not await verify_entity(client, token, "seo/projects", project["id"]):
        raise RuntimeError(f"Failed to verify project {project['id']}")
    
    return project

async def create_tracked_page(client: AsyncClient, token: dict, page_data: dict) -> dict:
    """Create a new tracked page."""
    response = await client.post(
        f"{BASE_URL}/seo/tracked-pages",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=page_data,
    )
    response.raise_for_status()
    page = response.json()
    
    if not await verify_entity(client, token, "seo/tracked-pages", page["id"]):
        raise RuntimeError(f"Failed to verify tracked page {page['id']}")
    
    return page

async def create_brief(client: AsyncClient, token: dict, brief_data: dict) -> dict:
    """Create a new SEO brief."""
    response = await client.post(
        f"{BASE_URL}/seo/briefs",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=brief_data,
    )
    response.raise_for_status()
    brief = response.json()

    if not await verify_entity(client, token, "seo/briefs", brief["id"]):
        raise RuntimeError(f"Failed to verify brief {brief['id']}")

    return brief

async def trigger_serp_search(client: AsyncClient, token: dict, brief_id: int) -> dict:
    """[DEPRECATED] Use process_brief instead."""
    logger.warning("Using deprecated function. Please use process_brief instead.")
    return await process_brief(client, token, brief_id)

async def wait_for_serp_results(brief_id: int, stats: TestStats, timeout: int = 60) -> tuple[bool, list[int]]:
    """Wait for SERP results to be available in the database."""
    async with async_session() as session:
        # First check if brief has failed
        brief = await session.get(Brief, brief_id)
        if brief and brief.status == "failed":
            logger.warning(f"Brief {brief_id} failed: {brief.brief_metadata.get('error', 'Unknown error')}")
            stats.errors_caught += 1
            return False, []

        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check brief status first
            brief = await session.get(Brief, brief_id)
            if brief and brief.status == "failed":
                logger.warning(f"Brief {brief_id} failed: {brief.brief_metadata.get('error', 'Unknown error')}")
                stats.errors_caught += 1
                return False, []

            # Check if we have SERP entries for this brief
            stmt = select(SerpQuery).where(SerpQuery.brief_id == brief_id)
            result = await session.execute(stmt)
            serp_query = result.scalar_one_or_none()
            
            if serp_query:
                logger.info(f"Found SERP query for brief {brief_id}: {serp_query.query}")
                stmt = select(SerpEntry).where(SerpEntry.serp_query_id == serp_query.id)
                result = await session.execute(stmt)
                entries = result.scalars().all()
                if entries:
                    logger.info(f"Found {len(entries)} SERP entries for brief {brief_id}")
                    # Update stats
                    stats.serp_queries_completed += 1
                    stats.competitor_pages_found += len(entries)
                    
                    # Log some details about the entries and collect competitor page IDs
                    competitor_page_ids = []
                    for i, entry in enumerate(entries[:5], 1):  # Show first 5 entries
                        logger.info(f"Entry {i}: Rank {entry.rank} - {entry.domain}")
                        if entry.competitor_page_id:
                            competitor_page_ids.append(entry.competitor_page_id)
                    return True, competitor_page_ids
                else:
                    logger.warning(f"SERP query exists but no entries found for brief {brief_id}")
            else:
                logger.debug(f"No SERP query found yet for brief {brief_id}, waiting...")
            
            await asyncio.sleep(0.1)  # Check more frequently
            
        logger.error(f"Timeout waiting for SERP results for brief {brief_id}")
        return False, []

async def wait_for_competitor_scraping(competitor_page_ids: list[int], stats: TestStats, timeout: int = 60) -> bool:
    """Wait for competitor page scraping to complete."""
    async with async_session() as session:
        start_time = asyncio.get_event_loop().time()
        failed_pages = []
        completed_pages = []
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check if we have snapshots for all competitor pages
            all_processed = True
            for comp_id in competitor_page_ids:
                if comp_id in completed_pages or comp_id in failed_pages:
                    continue
                    
                stmt = select(CompetitorSnapshot).where(
                    CompetitorSnapshot.competitor_page_id == comp_id
                )
                result = await session.execute(stmt)
                snapshot = result.scalar_one_or_none()
                
                if not snapshot:
                    all_processed = False
                    logger.debug(f"No snapshot yet for competitor page {comp_id}")
                elif snapshot.status == "error":
                    failed_pages.append(comp_id)
                    logger.warning(f"Scraping failed for competitor page {comp_id}: {snapshot.error_message}")
                else:
                    completed_pages.append(comp_id)
                    stats.competitor_pages_scraped += 1
                    logger.info(f"Snapshot completed for competitor page {comp_id}")
            
            if all_processed:
                if failed_pages:
                    logger.warning(f"Scraping completed with {len(failed_pages)} failures out of {len(competitor_page_ids)} pages")
                    logger.warning(f"Failed page IDs: {failed_pages}")
                return len(completed_pages) > 0  # Return true if at least one page was scraped successfully
            
            await asyncio.sleep(2)  # Wait before checking again
        
        logger.error(f"Timeout waiting for competitor page scraping. Completed: {len(completed_pages)}, Failed: {len(failed_pages)}, Pending: {len(competitor_page_ids) - len(completed_pages) - len(failed_pages)}")
        return False

async def check_worker_health() -> bool:
    """Check if ARQ worker is healthy by checking Redis."""
    try:
        redis = await create_pool(RedisSettings(host=settings.REDIS_QUEUE_HOST))
        health = await redis.get('arq:worker:health')
        await redis.aclose()
        return bool(health)
    except Exception as e:
        logger.error(f"Worker health check failed: {e}")
        return False

async def wait_for_queue_completion(timeout: int = 300) -> bool:
    """Wait for ARQ queue to be empty."""
    try:
        redis = await create_pool(RedisSettings(host=settings.REDIS_QUEUE_HOST))
        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check all possible queue keys (high, default, low priority)
            queue_keys = ['arq:queue:high', 'arq:queue:default', 'arq:queue:low']
            total_jobs = 0
            
            for key in queue_keys:
                try:
                    size = await redis.llen(key)
                    total_jobs += size
                except Exception as e:
                    logger.debug(f"Queue {key} not found or wrong type: {e}")
                    continue
            
            if total_jobs == 0:
                logger.info("All queues are empty")
                await redis.aclose()
                return True
                
            logger.debug(f"Total jobs in queue: {total_jobs}")
            await asyncio.sleep(5)
            
        logger.warning(f"Queue check timed out after {timeout} seconds")
        await redis.aclose()
        return False
    except Exception as e:
        logger.error(f"Queue check failed: {e}")
        return False

async def stress_test(client: AsyncClient, token: dict, project_id: int, stats: TestStats) -> None:
    """Run stress test with multiple briefs in parallel."""
    # Create multiple briefs
    briefs = []
    for brief_data in STRESS_TEST_BRIEFS:
        brief_data["project_id"] = project_id
        try:
            brief = await create_brief(client, token, brief_data)
            briefs.append(brief)
            stats.briefs_created += 1
        except Exception as e:
            logger.error(f"Failed to create brief: {e}")
            stats.errors_caught += 1

    # Process briefs in parallel
    tasks = []
    for brief in briefs:
        task = asyncio.create_task(process_brief(client, token, brief["id"], stats))
        tasks.append(task)

    # Wait for all tasks to complete
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Process results
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"Brief processing failed: {result}")
            stats.errors_caught += 1
        else:
            stats.briefs_processed += 1

    # Wait for queue to be empty
    if not await wait_for_queue_completion():
        logger.warning("Queue did not empty within timeout")

async def verify_database_state() -> Dict[str, int]:
    """Verify database state after tests."""
    async with async_session() as session:
        stats = {}
        
        # Count briefs
        result = await session.execute(select(func.count(Brief.id)))
        stats['briefs'] = result.scalar()
        
        # Count SERP queries
        result = await session.execute(select(func.count(SerpQuery.id)))
        stats['serp_queries'] = result.scalar()
        
        # Count competitor pages
        result = await session.execute(select(func.count(CompetitorPage.id)))
        stats['competitor_pages'] = result.scalar()
        
        # Count snapshots
        result = await session.execute(select(func.count(CompetitorSnapshot.id)))
        stats['snapshots'] = result.scalar()
        
        return stats

async def process_brief(client: AsyncClient, token: dict, brief_id: int, stats: Optional[TestStats] = None) -> dict:
    """Process a brief through the content analysis pipeline."""
    response = await client.post(
        f"{BASE_URL}/seo/briefs/{brief_id}/process",
        headers={"Authorization": f"Bearer {token['access_token']}"}
    )
    response.raise_for_status()
    result = response.json()
    
    if stats:
        # Check brief status immediately after process call
        async with async_session() as session:
            brief = await session.get(Brief, brief_id)
            if brief and brief.status == "failed":
                logger.info(f"Brief {brief_id} failed immediately: {brief.brief_metadata.get('error', 'Unknown error')}")
                stats.errors_caught += 1
                return result

        # Wait for brief status to be updated if not failed immediately
        async with async_session() as session:
            start_time = asyncio.get_event_loop().time()
            while (asyncio.get_event_loop().time() - start_time) < 10:  # 10 second timeout
                brief = await session.get(Brief, brief_id)
                if brief and brief.status == "failed":
                    logger.info(f"Brief {brief_id} failed: {brief.brief_metadata.get('error', 'Unknown error')}")
                    stats.errors_caught += 1
                    return result
                elif brief and brief.status == "completed":
                    # Wait for SERP results and competitor scraping
                    success, competitor_ids = await wait_for_serp_results(brief_id, stats)
                    if success and competitor_ids:
                        await wait_for_competitor_scraping(competitor_ids, stats)
                    return result
                await asyncio.sleep(0.1)  # Check frequently
    
    return result

async def main():
    """Run the enhanced business flow test."""
    stats = TestStats()
    
    try:
        # Check worker health first
        if not await check_worker_health():
            logger.error("ARQ worker is not healthy. Aborting tests.")
            return

        # Configure client with increased timeouts
        timeout = httpx.Timeout(
            connect=30.0,  # connection timeout
            read=30.0,     # read timeout
            write=30.0,    # write timeout
            pool=30.0      # pool timeout
        )
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
        
        async with AsyncClient(
            base_url=BASE_URL,
            follow_redirects=True,
            timeout=timeout,
            limits=limits
        ) as client:
            # Check if API is available
            try:
                health_check = await client.get(f"{BASE_URL}/health")
                health_check.raise_for_status()
                logger.info("✅ API server is available")
            except Exception as e:
                logger.error(f"❌ API server is not available: {str(e)}")
                logger.error("Please make sure the FastAPI server is running on http://localhost:8000")
                return

            # Login
            try:
                logger.info("Logging in as admin...")
                auth_data = await login(client)
                logger.info("✅ Login successful")
            except Exception as e:
                logger.error(f"❌ Login failed: {str(e)}")
                logger.error("Please check your ADMIN_EMAIL and ADMIN_PASSWORD in settings")
                return

            # Create tenant
            tenant = await create_tenant(client, auth_data, TEST_TENANT)
            logger.info(f"✅ Tenant created with ID: {tenant['id']}")

            # Create project
            TEST_PROJECT["tenant_id"] = tenant["id"]
            project = await create_project(client, auth_data, TEST_PROJECT)
            logger.info(f"✅ Project created with ID: {project['id']}")

            # Run happy path test
            logger.info("\n=== Running Happy Path Test ===")
            TEST_PAGE["tenant_id"] = tenant["id"]
            page = await create_tracked_page(client, auth_data, TEST_PAGE)
            
            TEST_BRIEF["project_id"] = project["id"]
            brief = await create_brief(client, auth_data, TEST_BRIEF)
            stats.briefs_created += 1
            
            # Process single brief
            result = await process_brief(client, auth_data, brief["id"], stats)
            logger.info(f"Single brief processing result: {result}")
            stats.briefs_processed += 1

            # Run stress test
            logger.info("\n=== Running Stress Test ===")
            await stress_test(client, auth_data, project["id"], stats)

            # Run error test cases
            logger.info("\n=== Running Error Test Cases ===")
            for error_case in ERROR_TEST_CASES:
                error_case["project_id"] = project["id"]
                try:
                    # Try to create the brief
                    brief = await create_brief(client, auth_data, error_case)
                    logger.info(f"Created brief with ID {brief['id']} for error case: {error_case['title']}")
                    
                    # If creation succeeds, try to process it
                    try:
                        result = await process_brief(client, auth_data, brief["id"], stats)
                        logger.info(f"Error case processing result: {result}")
                        
                        # Check if the brief was marked as failed
                        async with async_session() as session:
                            brief_check = await session.get(Brief, brief["id"])
                            if brief_check and brief_check.status == "failed":
                                logger.info(f"✅ Brief {brief['id']} failed as expected: {brief_check.brief_metadata.get('error', 'Unknown error')}")
                                stats.errors_caught += 1
                            else:
                                logger.warning(f"❌ Brief {brief['id']} did not fail as expected")
                    except Exception as e:
                        logger.info(f"✅ Expected processing error caught: {str(e)}")
                        stats.errors_caught += 1
                except HTTPError as e:
                    if e.response.status_code == 422:
                        logger.info(f"✅ Expected validation error caught at API level: {str(e)}")
                        stats.errors_caught += 1
                    else:
                        raise
                except Exception as e:
                    logger.error(f"Unexpected error in error test case: {str(e)}")
                    raise

            # Verify final database state
            logger.info("\n=== Verifying Database State ===")
            db_stats = await verify_database_state()
            logger.info("Database statistics:")
            for key, value in db_stats.items():
                logger.info(f"{key}: {value}")

            # Print test summary
            stats.print_summary()

    except Exception as e:
        logger.error(f"Fatal error in test suite: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main()) 