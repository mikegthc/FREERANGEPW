#!/usr/bin/env python3
"""Test script to verify task chain improvements and deadlock resolution."""
import asyncio
import logging
import random
import sys
import os
import csv
from pathlib import Path
from datetime import datetime, UTC, timedelta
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
from src.app.core.redis_pool import get_redis_client_from_config

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_task_chain_improvements.log')
    ]
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD
MOCK_DATA = os.environ.get("MOCK_DATA", "true").lower() == "true"
EXAMPLE_BRIEFS_PATH = Path(__file__).parent.parent.parent / "data" / "brief_examples.csv"

class TestStats:
    """Track test statistics."""
    def __init__(self):
        self.briefs_created = 0
        self.briefs_processed = 0
        self.serp_queries_completed = 0
        self.competitor_pages_found = 0
        self.competitor_pages_scraped = 0
        self.errors_caught = 0
        self.deadlocks_resolved = 0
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
        logger.info(f"Deadlocks Resolved: {self.deadlocks_resolved}")
        if self.briefs_processed > 0:
            logger.info(f"Average Time per Brief: {duration/self.briefs_processed:.2f} seconds")

async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    # Step 1: Login with credentials
    login_data = {
        "email": settings.ADMIN_EMAIL,
        "password": settings.ADMIN_PASSWORD
    }
    
    try:
        response = await client.post(
            "/login/",
            json=login_data
        )
        
        if response.status_code != 200:
            logger.error(f"Login failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()
            
        token_data = response.json()
        logger.info("✅ Login successful!")
        
        return token_data
        
    except Exception as e:
        logger.error(f"Login failed: {str(e)}")
        raise

async def get_current_user_info(client: AsyncClient, token: dict) -> dict:
    """Get current user info including default tenant."""
    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token['access_token']}"}
    )
    response.raise_for_status()
    return response.json()

async def get_german_tenant_id(client: AsyncClient, token: dict) -> int:
    """Get the German tenant ID."""
    try:
        # Get all tenants
        response = await client.get(
            "/seo/tenants",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        response.raise_for_status()
        tenants = response.json()
        
        # Find the German tenant by domain
        german_tenant = next((t for t in tenants if t["domain"] == "allianz.de"), None)
        if not german_tenant:
            raise ValueError("German tenant (allianz.de) not found. Please run create_first_superuser.py first.")
            
        return german_tenant["id"]
    except Exception as e:
        logger.error(f"Failed to get German tenant: {str(e)}")
        raise

def load_briefs_from_csv() -> List[Dict[str, Any]]:
    """Load brief examples from CSV file."""
    briefs = []
    
    try:
        with open(EXAMPLE_BRIEFS_PATH, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Extract essential fields for creating a new brief
                brief = {
                    "title": row["title"],
                    "description": row["description"] if row["description"] != "NULL" else None,
                    "status": "draft",  # Always create as draft regardless of the CSV status
                    "priority": int(row["priority"]) if row["priority"] and row["priority"] != "NULL" else None,
                    "focus_keyword": row["focus_keyword"],
                    "country": row["country"],
                    "language": row["language"],
                    # Parse URL from brief_metadata if possible
                    "url": None,  # Will extract from metadata
                }
                
                # Try to extract URL from brief_metadata
                if row["brief_metadata"] and row["brief_metadata"] != "NULL":
                    try:
                        metadata = json.loads(row["brief_metadata"].replace('""', '"'))
                        if "tracked_page_url" in metadata:
                            brief["url"] = metadata["tracked_page_url"]
                    except Exception:
                        pass
                
                # Skip incomplete briefs
                if not brief["focus_keyword"] or not brief["country"] or not brief["language"]:
                    continue
                
                briefs.append(brief)
    except Exception as e:
        logger.error(f"Failed to load briefs from CSV: {str(e)}")
        # Provide some default briefs if CSV loading fails
        briefs = [
            {
                "title": "E-Auto Versicherung Test",
                "description": "Test brief for E-Auto insurance",
                "status": "draft",
                "priority": 1,
                "focus_keyword": "E-Auto Versicherung",
                "country": "DE",
                "language": "DE",
                "url": "https://www.allianz.de/auto/kfz-versicherung/elektroauto-versicherung/"
            },
            {
                "title": "Comprehensive Travel Insurance Test",
                "description": "Test brief for comprehensive travel insurance",
                "status": "draft",
                "priority": 1,
                "focus_keyword": "comprehensive travel insurance",
                "country": "AU",
                "language": "EN",
                "url": "https://www.allianz.com.au/travel-insurance/comprehensive.html"
            }
        ]
    
    return briefs

async def create_brief(client: AsyncClient, token: dict, brief_data: dict) -> dict:
    """Create a new SEO brief."""
    try:
        # Get German tenant ID
        tenant_id = await get_german_tenant_id(client, token)
        
        # Get current user info to get user ID
        user_info = await get_current_user_info(client, token)
        
        # Add tenant_id and created_by_id to brief data
        doc_data = {
            **brief_data,  # Include all brief data
            "created_by_id": user_info["id"],
            "tenant_id": tenant_id
        }
        
        response = await client.post(
            "/seo/briefs",
            headers={"Authorization": f"Bearer {token['access_token']}"},
            json=doc_data
        )
        response.raise_for_status()
        brief = response.json()
        logger.info(f"Created brief: {brief['title']} (ID: {brief['id']}) for keyword '{brief['focus_keyword']}'")
        return brief
            
    except httpx.HTTPStatusError as e:
        logger.error(f"Failed to create brief: {str(e)}")
        logger.error(f"Response status: {e.response.status_code}")
        logger.error(f"Response text: {e.response.text}")
        if 'doc_data' in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error creating brief: {str(e)}")
        if 'doc_data' in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise

async def process_brief(client: AsyncClient, token: dict, brief_id: int, stats: Optional[TestStats] = None) -> dict:
    """Process a brief through the content analysis pipeline."""
    try:
        response = await client.post(
            f"/seo/briefs/{brief_id}/process",
            headers={"Authorization": f"Bearer {token['access_token']}"},
            params={"mock_data": MOCK_DATA}  # Add mock_data parameter
        )

        # wait random amount of time between 10 and 50 seconds
        await asyncio.sleep(random.randint(10, 50))

        response.raise_for_status()
        result = response.json()
        
        if stats:
            # Check brief status immediately after process call
            async with async_session() as session:
                brief = await session.get(Brief, brief_id)
                if brief and brief.status == "failed":
                    error_msg = brief.brief_metadata.get('error', 'Unknown error')
                    logger.error(f"Brief {brief_id} failed immediately: {error_msg}")
                    stats.errors_caught += 1
                    return result

                # Check if deadlock was resolved
                if brief and brief.brief_metadata and brief.brief_metadata.get('deadlock_resolved', False):
                    logger.info(f"Deadlock was detected and resolved for brief {brief_id}")
                    stats.deadlocks_resolved += 1
                
                # Wait for brief status to be updated
                start_time = asyncio.get_event_loop().time()
                max_wait_time = 300  # 5 minutes timeout
                while (asyncio.get_event_loop().time() - start_time) < max_wait_time:
                    brief = await session.get(Brief, brief_id)
                    if brief and brief.status == "failed":
                        error_msg = brief.brief_metadata.get('error', 'Unknown error')
                        logger.error(f"Brief {brief_id} failed: {error_msg}")
                        stats.errors_caught += 1
                        return result
                    elif brief and brief.status == "completed":
                        logger.info(f"Brief {brief_id} completed successfully")
                        stats.briefs_processed += 1
                        
                        # Check for SERP results
                        stmt = select(SerpQuery).where(SerpQuery.brief_id == brief_id)
                        result = await session.execute(stmt)
                        serp_query = result.scalar_one_or_none()
                        
                        if serp_query:
                            stats.serp_queries_completed += 1
                            
                            # Check for SERP entries
                            stmt = select(SerpEntry).where(SerpEntry.serp_query_id == serp_query.id)
                            result = await session.execute(stmt)
                            entries = result.scalars().all()
                            
                            if entries:
                                stats.competitor_pages_found += len(entries)
                                
                                # Check for competitor snapshots
                                competitor_ids = []
                                for entry in entries:
                                    if entry.competitor_page_id:
                                        competitor_ids.append(entry.competitor_page_id)
                                
                                if competitor_ids:
                                    # Get competitor snapshots
                                    stmt = select(func.count(CompetitorSnapshot.id)).where(
                                        CompetitorSnapshot.competitor_page_id.in_(competitor_ids),
                                        CompetitorSnapshot.status == "completed"
                                    )
                                    result = await session.execute(stmt)
                                    snapshot_count = result.scalar()
                                    
                                    if snapshot_count > 0:
                                        stats.competitor_pages_scraped += snapshot_count
                                
                        return result
                    
                    # Check monitoring endpoint for task status
                    try:
                        response = await client.get(
                            f"/monitoring/tasks/active",
                            headers={"Authorization": f"Bearer {token['access_token']}"}
                        )
                        
                        if response.status_code == 200:
                            active_tasks = response.json()
                            for task in active_tasks:
                                if task["brief_id"] == str(brief_id):
                                    logger.info(f"Brief {brief_id} - Current task: {task['current_task']}, Progress: {task['progress']:.1f}%")
                    except Exception as e:
                        logger.warning(f"Failed to check task status: {str(e)}")
                    
                    await asyncio.sleep(10)  # Check every 10 seconds
                
                logger.warning(f"Timeout waiting for brief {brief_id} to complete after {max_wait_time} seconds")
                return result
        
        return result
        
    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}")
        if stats:
            stats.errors_caught += 1
        raise

async def check_for_deadlocks(client: AsyncClient, token: dict) -> List[dict]:
    """Check for stuck tasks using the monitoring endpoint."""
    try:
        response = await client.get(
            f"/monitoring/tasks/stuck",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        if response.status_code == 200:
            stuck_tasks = response.json()
            if stuck_tasks:
                logger.warning(f"Found {len(stuck_tasks)} stuck tasks")
                for task in stuck_tasks:
                    logger.warning(f"Stuck task on brief {task['brief_id']}: {task['current_task']} running for {task['runtime_minutes']:.1f} minutes")
            return stuck_tasks
        return []
    except Exception as e:
        logger.error(f"Error checking for deadlocks: {str(e)}")
        return []

async def reset_stuck_task(client: AsyncClient, token: dict, brief_id: int) -> bool:
    """Reset a stuck task using the monitoring endpoint."""
    try:
        response = await client.post(
            f"/monitoring/tasks/{brief_id}/reset",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        if response.status_code == 200:
            result = response.json()
            logger.info(f"Reset task result: {result}")
            return result.get("status") == "success"
        return False
    except Exception as e:
        logger.error(f"Error resetting stuck task for brief {brief_id}: {str(e)}")
        return False

async def run_concurrent_briefs(client: AsyncClient, token: dict, briefs: List[Dict], max_concurrent: int = 3):
    """Run multiple briefs concurrently to test deadlock detection."""
    stats = TestStats()
    
    # Create all briefs first
    created_briefs = []
    for brief_data in briefs:
        try:
            brief = await create_brief(client, token, brief_data)
            created_briefs.append(brief)
            stats.briefs_created += 1
        except Exception as e:
            logger.error(f"Failed to create brief {brief_data['title']}: {str(e)}")
    
    # Process briefs in batches for better control
    for i in range(0, len(created_briefs), max_concurrent):
        batch = created_briefs[i:i + max_concurrent]
        
        # Start processing briefs in this batch
        tasks = []
        for brief in batch:
            task = asyncio.create_task(process_brief(client, token, brief["id"], stats))
            tasks.append(task)
        
        # Wait for all tasks in this batch to complete
        await asyncio.gather(*tasks, return_exceptions=True)
        
        # Check for deadlocks after each batch
        stuck_tasks = await check_for_deadlocks(client, token)
        for task in stuck_tasks:
            brief_id = int(task["brief_id"])
            logger.info(f"Attempting to reset stuck task for brief {brief_id}")
            if await reset_stuck_task(client, token, brief_id):
                stats.deadlocks_resolved += 1
    
    return stats

async def main():
    """Run the test script to verify task chain improvements."""
    try:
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
                health_check = await client.get("/health")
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

            # Load briefs from CSV
            briefs = load_briefs_from_csv()
            logger.info(f"Loaded {len(briefs)} briefs from CSV")
            
            # Run concurrent briefs to test deadlock detection
            logger.info(f"\n=== Running concurrent briefs with mock_data={MOCK_DATA} ===")
            stats = await run_concurrent_briefs(client, auth_data, briefs[:5], max_concurrent=3)
            
            # Print test summary
            stats.print_summary()

    except Exception as e:
        logger.error(f"Fatal error in test suite: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main()) 