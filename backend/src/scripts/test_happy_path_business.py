#!/usr/bin/env python3
"""Test script to demonstrate the SERP search business flow with stress testing."""

import asyncio
import logging
import sys
from collections.abc import Awaitable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

import json

import httpx
from arq.connections import RedisSettings, create_pool
from httpx import AsyncClient
from sqlalchemy import func, select

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import CompetitorSnapshot, SerpEntry, SerpQuery

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Test Data
TEST_BRIEF = {
    "title": "Private Health Insurance Page Optimization - German Market",
    "description": "Comprehensive SEO optimization plan for private health insurance page targeting the German market",
    "status": "draft",
    "priority": 1,
    "focus_keyword": "krankenversicherung",  # German keyword for "health insurance"
    "country": "DE",  # Germany
    "language": "DE",  # German
    "url": "https://www.allianz.de/gesundheit/private-krankenversicherung/",  # Live URL
    "page_type": "product",  # Page type
    "brief_metadata": {
        "target_audience": "German residents seeking private health insurance",
        "competitors": ["debeka.de", "axa.de", "dkv.com", "hallesche.de", "signal-iduna.de"],
        "market_segment": "Private Health Insurance",
        "target_region": "Germany",
        "content_goals": [
            "Explain private health insurance benefits",
            "Compare with public insurance",
            "Highlight Allianz advantages",
        ],
    },
}

# Add more test briefs for stress testing
STRESS_TEST_BRIEFS = [
    {
        "title": f"Health Insurance Variant {i} - German Market",
        "description": f"SEO optimization plan for health insurance variant {i}",
        "status": "draft",
        "priority": i % 3 + 1,  # Mix of priorities
        "focus_keyword": f"krankenversicherung {['vergleich', 'kosten', 'leistungen', 'beratung', 'wechsel'][i % 5]}",  # Different aspects
        "country": "DE",
        "language": "DE",
        "url": f"https://www.allianz.de/gesundheit/private-krankenversicherung/{['vergleich', 'kosten', 'leistungen', 'beratung', 'wechsel'][i % 5]}/",
        "page_type": "product",
        "brief_metadata": {
            "target_audience": "German residents seeking private health insurance",
            "competitors": ["debeka.de", "axa.de", "dkv.com", "hallesche.de", "signal-iduna.de"],
            "market_segment": "Private Health Insurance",
            "content_focus": ["vergleich", "kosten", "leistungen", "beratung", "wechsel"][i % 5],
        },
    }
    for i in range(1, 6)  # Create 5 test briefs for stress test
]

# Add error test cases
ERROR_TEST_CASES = [
    {
        "title": "Invalid Brief - Empty Keyword",
        "description": "This brief should fail due to empty keyword",
        "status": "draft",
        "priority": 1,
        "focus_keyword": "",  # This should fail validation
        "country": "DE",
        "language": "DE",
        "url": "https://www.allianz.de/gesundheit/private-krankenversicherung/",
        "page_type": "product",
    },
    {
        "title": "Invalid Brief - Invalid Country",
        "description": "This brief should fail due to invalid country",
        "status": "draft",
        "priority": 1,
        "focus_keyword": "krankenversicherung",
        "country": "xx",  # Invalid country code
        "language": "DE",
        "url": "https://www.allianz.de/gesundheit/private-krankenversicherung/",
        "page_type": "product",
    },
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
        if self.briefs_processed > 0:
            logger.info(f"Average Time per Brief: {duration / self.briefs_processed:.2f} seconds")


async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    # Step 1: Login with credentials
    login_data = {
        "email": settings.ADMIN_EMAIL,  # admin@example.com from .env
        "password": settings.ADMIN_PASSWORD,  # admin123 from .env
    }

    try:
        response = await client.post(
            "/login/",  # Use the JSON endpoint
            json=login_data,  # Send as JSON
        )

        if response.status_code != 200:
            logger.error(f"Login failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()

        token_data: dict[str, Any] = response.json()
        logger.info("✅ Login successful!")
        logger.info(f"User details: {json.dumps(token_data['user'], indent=2)}")

        return token_data

    except Exception as e:
        logger.error(f"Login failed: {str(e)}")
        raise


async def get_current_user_info(
    client: AsyncClient, token: dict[str, Any]
) -> dict[str, Any]:
    """Get current user info including default tenant."""
    response = await client.get("/users/me", headers={"Authorization": f"Bearer {token['access_token']}"})
    response.raise_for_status()
    user_info: dict[str, Any] = response.json()
    return user_info


async def get_german_tenant_id(client: AsyncClient, token: dict[str, Any]) -> int:
    """Get the German tenant ID."""
    try:
        # Get all tenants
        response = await client.get("/seo/tenants", headers={"Authorization": f"Bearer {token['access_token']}"})
        response.raise_for_status()
        tenants = response.json()

        # Find the German tenant by domain
        german_tenant = next((t for t in tenants if t["domain"] == "allianz.de"), None)
        if not german_tenant:
            raise ValueError("German tenant (allianz.de) not found. Please run create_first_superuser.py first.")
        german_tenant_id: int = german_tenant["id"]
        return german_tenant_id
    except Exception as e:
        logger.error(f"Failed to get German tenant: {str(e)}")
        raise


async def create_brief(
    client: AsyncClient, token: dict[str, Any], brief_data: dict[str, Any]
) -> dict[str, Any]:
    """Create a new SEO brief."""
    try:
        # Get German tenant ID
        tenant_id = await get_german_tenant_id(client, token)

        # Get current user info to get user ID
        user_info = await get_current_user_info(client, token)

        # Add tenant_id and created_by_id to brief data
        doc_data = {
            **brief_data,  # Include all brief data
            "created_by_id": user_info["id"],  # Get user ID from /users/me endpoint
            "tenant_id": tenant_id,
        }

        response = await client.post(
            "/seo/briefs",  # The endpoint is mounted at /seo/briefs
            headers={"Authorization": f"Bearer {token['access_token']}"},
            json=doc_data,
        )
        response.raise_for_status()
        brief: dict[str, Any] = response.json()
        logger.info(f"Created brief: {brief['title']} (ID: {brief['id']})")
        return brief

    except httpx.HTTPStatusError as e:
        logger.error(f"Failed to create brief: {str(e)}")
        logger.error(f"Response status: {e.response.status_code}")
        logger.error(f"Response text: {e.response.text}")
        if "doc_data" in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error creating brief: {str(e)}")
        if "doc_data" in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise


async def check_worker_health() -> bool:
    """Check if ARQ worker is healthy."""
    try:
        redis = await create_pool(
            RedisSettings(
                host=settings.REDIS_QUEUE_HOST,
                port=settings.REDIS_QUEUE_PORT,
                username=settings.REDIS_QUEUE_USERNAME
                if hasattr(settings, "REDIS_QUEUE_USERNAME") and settings.REDIS_QUEUE_USERNAME
                else None,
                password=settings.REDIS_QUEUE_PASSWORD
                if hasattr(settings, "REDIS_QUEUE_PASSWORD") and settings.REDIS_QUEUE_PASSWORD
                else None,
                ssl=settings.REDIS_QUEUE_SSL_ENABLED
                if hasattr(settings, "REDIS_QUEUE_SSL_ENABLED") and settings.REDIS_QUEUE_SSL_ENABLED
                else False,
                database=settings.REDIS_DB,
            )
        )
        health = await redis.get("arq:worker:default:health")  # Use the default worker health key
        await redis.aclose()
        return health is not None
    except Exception as e:
        logger.error(f"Failed to check worker health: {e}")
        return False


async def wait_for_queue_completion(timeout: int = 60) -> bool:
    """Wait for ARQ queue to be empty."""
    redis = await create_pool(
        RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            username=(
                settings.REDIS_QUEUE_USERNAME
                if hasattr(settings, "REDIS_QUEUE_USERNAME")
                and settings.REDIS_QUEUE_USERNAME
                else None
            ),
            password=(
                settings.REDIS_QUEUE_PASSWORD
                if hasattr(settings, "REDIS_QUEUE_PASSWORD")
                and settings.REDIS_QUEUE_PASSWORD
                else None
            ),
            ssl=(
                settings.REDIS_QUEUE_SSL_ENABLED
                if hasattr(settings, "REDIS_QUEUE_SSL_ENABLED")
                and settings.REDIS_QUEUE_SSL_ENABLED
                else False
            ),
        )
    )

    start_time = asyncio.get_event_loop().time()
    while (asyncio.get_event_loop().time() - start_time) < timeout:
        queue_size = await cast(
            Awaitable[int], redis.llen("arq:queue:default")
        )  # Use the default queue name
        if queue_size == 0:
            await redis.aclose()
            return True
        await asyncio.sleep(1)

    await redis.aclose()
    return False


async def wait_for_serp_results(brief_id: int, stats: TestStats, timeout: int = 60) -> tuple[bool, list[int]]:
    """Wait for SERP results to be available in the database."""
    async with async_session() as session:
        # First check if brief has failed
        if (brief := await session.get(Brief, brief_id)) is None:
            logger.warning(f"Brief {brief_id} not found")
            stats.errors_caught += 1
            return False, []
        if (brief_metadata := brief.analysis_metadata) is None:
            logger.warning(f"Brief {brief_id} has no metadata")
            stats.errors_caught += 1
            return False, []
        if brief.status == "failed":
            logger.warning(
                f"Brief {brief_id} failed: {brief_metadata.get('error', 'Unknown error')}"
            )
            stats.errors_caught += 1
            return False, []

        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check brief status first
            if (brief := await session.get(Brief, brief_id)) is None:
                logger.warning(f"Brief {brief_id} not found")
                stats.errors_caught += 1
                return False, []
            if (brief_metadata := brief.analysis_metadata) is None:
                logger.warning(f"Brief {brief_id} has no metadata")
                stats.errors_caught += 1
                return False, []

            if brief.status == "failed":
                logger.warning(
                    f"Brief {brief_id} failed: {brief_metadata.get('error', 'Unknown error')}"
                )
                stats.errors_caught += 1
                return False, []

            # Check if we have SERP entries for this brief
            stmt_sq = select(SerpQuery).where(SerpQuery.document_id == brief_id)
            result_sq = await session.execute(stmt_sq)
            serp_query = result_sq.scalar_one_or_none()

            if serp_query:
                stmt_se = select(SerpEntry).where(
                    SerpEntry.serp_query_id == serp_query.id
                )
                result_se = await session.execute(stmt_se)
                entries = result_se.scalars().all()
                if entries:
                    logger.info(f"Found {len(entries)} SERP entries for brief {brief_id}")
                    stats.serp_queries_completed += 1
                    stats.competitor_pages_found += len(entries)

                    competitor_page_ids = []
                    for entry in entries:
                        if entry.competitor_page_id:
                            competitor_page_ids.append(entry.competitor_page_id)

                    return True, competitor_page_ids

            await asyncio.sleep(1)

        logger.warning(f"Timeout waiting for SERP results for brief {brief_id}")
        return False, []


async def wait_for_competitor_scraping(competitor_ids: list[int], stats: TestStats, timeout: int = 60) -> bool:
    """Wait for competitor pages to be scraped."""
    if not competitor_ids:
        return True

    async with async_session() as session:
        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check for snapshots
            stmt = select(func.count(CompetitorSnapshot.id)).where(
                CompetitorSnapshot.competitor_page_id.in_(competitor_ids), CompetitorSnapshot.status == "completed"
            )
            result = await session.execute(stmt)
            completed_count = result.scalar()

            if completed_count == len(competitor_ids):
                stats.competitor_pages_scraped += completed_count
                return True

            await asyncio.sleep(1)

        logger.warning(f"Timeout waiting for competitor scraping. {completed_count}/{len(competitor_ids)} completed")
        stats.competitor_pages_scraped += completed_count
        return False


async def stress_test(client: AsyncClient, token: dict, stats: TestStats) -> None:
    """Run stress test with multiple briefs in parallel."""
    # Create multiple briefs
    briefs = []
    for brief_data in STRESS_TEST_BRIEFS:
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


async def process_brief(client: AsyncClient, token: dict, brief_id: int, stats: TestStats | None = None) -> dict:
    """Process a brief through the content analysis pipeline."""
    try:
        response = await client.post(
            f"/seo/briefs/{brief_id}/process", headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json()

        if stats:
            # Check brief status immediately after process call
            async with async_session() as session:
                if (brief := await session.get(Brief, brief_id)) is None:
                    logger.warning(f"Brief {brief_id} not found")
                    stats.errors_caught += 1
                    return result
                if (brief_metadata := brief.analysis_metadata) is None:
                    logger.warning(f"Brief {brief_id} metadata not found")
                    stats.errors_caught += 1
                    return result

                if brief.status == "failed":
                    error_msg = brief_metadata.get("error", "Unknown error")
                    logger.error(f"Brief {brief_id} failed immediately: {error_msg}")
                    stats.errors_caught += 1
                    return result

                # Wait for brief status to be updated if not failed immediately
                start_time = asyncio.get_event_loop().time()
                while (asyncio.get_event_loop().time() - start_time) < 60:  # Increased timeout to 60 seconds
                    if (brief := await session.get(Brief, brief_id)) is None:
                        logger.warning(f"Brief {brief_id} not found")
                        stats.errors_caught += 1
                        return result
                    if (brief_metadata := brief.analysis_metadata) is None:
                        logger.warning(f"Brief {brief_id} metadata not found")
                        stats.errors_caught += 1
                        return result
                    if brief.status == "failed":
                        error_msg = brief_metadata.get("error", "Unknown error")
                        logger.error(f"Brief {brief_id} failed: {error_msg}")
                        stats.errors_caught += 1
                        return result
                    elif brief and brief.status == "completed":
                        logger.info(f"Brief {brief_id} completed successfully")
                        stats.briefs_processed += 1

                        # Wait for SERP results and competitor scraping
                        success, competitor_ids = await wait_for_serp_results(brief_id, stats, timeout=60)
                        if success and competitor_ids:
                            await wait_for_competitor_scraping(competitor_ids, stats, timeout=60)
                        return result

                    # Check if we have any SERP queries in progress
                    stmt_sq = select(SerpQuery).where(SerpQuery.document_id == brief_id)
                    result_sq = await session.execute(stmt_sq)
                    serp_query = result_sq.scalar_one_or_none()
                    if serp_query:
                        logger.info(f"SERP query in progress for brief {brief_id}")

                    await asyncio.sleep(2)  # Increased sleep interval

                logger.warning(f"Timeout waiting for brief {brief_id} to complete")
                return result

        return result

    except Exception as e:
        logger.error(f"Error processing brief {brief_id}: {str(e)}")
        if stats:
            stats.errors_caught += 1
        raise


async def main():
    """Run the enhanced business flow test."""
    stats = TestStats()

    try:
        # Check worker health first
        # if not await check_worker_health():
        #     logger.error("ARQ worker is not healthy. Aborting tests.")
        #     return

        # Configure client with increased timeouts
        timeout = httpx.Timeout(
            connect=30.0,  # connection timeout
            read=30.0,  # read timeout
            write=30.0,  # write timeout
            pool=30.0,  # pool timeout
        )
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)

        async with AsyncClient(base_url=BASE_URL, follow_redirects=True, timeout=timeout, limits=limits) as client:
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

            # Run single brief test
            logger.info("\n=== Running Single Brief Test ===")
            brief = await create_brief(client, auth_data, TEST_BRIEF)
            stats.briefs_created += 1

            # Process brief
            logger.info(f"Processing brief {brief['id']}...")
            result = await process_brief(client, auth_data, brief["id"], stats)
            logger.info(f"Brief processing initiated: {result}")

            # Wait for brief to complete
            async with async_session() as session:
                start_time = asyncio.get_event_loop().time()
                brief_id = brief["id"]  # Store the ID before getting the Brief object
                timeout_seconds = 300  # 5 minute timeout
                check_interval = 5  # Check every 5 seconds

                while (asyncio.get_event_loop().time() - start_time) < timeout_seconds:
                    brief = await session.get(Brief, brief_id)
                    current_status = brief.status if brief else "not found"
                    logger.info(f"Brief {brief_id} status: {current_status}")

                    if brief and brief.status == "failed":
                        error_msg = (
                            brief.analysis_metadata.get("error", "Unknown error")
                            if brief.analysis_metadata
                            else "Unknown error"
                        )
                        logger.error(f"Brief {brief.id} failed: {error_msg}")
                        stats.errors_caught += 1
                        break
                    elif brief and brief.status == "completed":
                        logger.info(f"Brief {brief.id} completed successfully")
                        stats.briefs_processed += 1

                        # Check for SERP results with timeout
                        serp_timeout = 60  # 1 minute timeout for SERP results
                        serp_start_time = asyncio.get_event_loop().time()
                        serp_found = False

                        while (asyncio.get_event_loop().time() - serp_start_time) < serp_timeout:
                            stmt = select(SerpQuery).where(
                                SerpQuery.document_id == brief.id
                            )
                            result = await session.execute(stmt)
                            serp_query = result.scalar_one_or_none()
                            if serp_query:
                                logger.info(f"Found SERP query for brief {brief.id}")
                                serp_found = True
                                break
                            await asyncio.sleep(check_interval)

                        if not serp_found:
                            logger.warning(f"No SERP results found for brief {brief.id} after {serp_timeout} seconds")
                            break

                        # Check SERP entries with timeout
                        entries_timeout = 60  # 1 minute timeout for entries
                        entries_start_time = asyncio.get_event_loop().time()
                        entries_found = False

                        while (asyncio.get_event_loop().time() - entries_start_time) < entries_timeout:
                            stmt = select(SerpEntry).where(SerpEntry.serp_query_id == serp_query.id)
                            result = await session.execute(stmt)
                            entries = result.scalars().all()
                            if entries:
                                logger.info(f"Found {len(entries)} SERP entries")
                                stats.serp_queries_completed += 1
                                stats.competitor_pages_found += len(entries)
                                entries_found = True
                                break
                            await asyncio.sleep(check_interval)

                        if not entries_found:
                            logger.warning(
                                f"No SERP entries found for brief {brief.id} after {entries_timeout} seconds"
                            )
                            break

                        # Check competitor snapshots with timeout
                        snapshots_timeout = 60  # 1 minute timeout for snapshots
                        for entry in entries:
                            snapshot_start_time = asyncio.get_event_loop().time()
                            snapshot_found = False

                            while (asyncio.get_event_loop().time() - snapshot_start_time) < snapshots_timeout:
                                stmt = select(CompetitorSnapshot).where(
                                    CompetitorSnapshot.competitor_page_id == entry.competitor_page_id,
                                    CompetitorSnapshot.status == "completed",
                                )
                                result = await session.execute(stmt)
                                snapshots = result.scalars().all()
                                if snapshots:
                                    logger.info(
                                        f"Found {len(snapshots)} completed snapshots for competitor {entry.domain}"
                                    )
                                    stats.competitor_pages_scraped += len(snapshots)
                                    snapshot_found = True
                                    break
                                await asyncio.sleep(check_interval)

                            if not snapshot_found:
                                logger.warning(
                                    f"No completed snapshots found for competitor {entry.domain} after {snapshots_timeout} seconds"
                                )

                        break

                    # Check if we have any SERP queries in progress
                    stmt = select(SerpQuery).where(SerpQuery.document_id == brief_id)
                    result = await session.execute(stmt)
                    serp_query = result.scalar_one_or_none()
                    if serp_query:
                        logger.info(f"SERP query in progress for brief {brief_id}")

                    await asyncio.sleep(check_interval)
                else:
                    logger.warning(f"Timeout waiting for brief {brief_id} to complete after {timeout_seconds} seconds")
                    stats.errors_caught += 1

            # Print test summary
            stats.print_summary()

    except Exception as e:
        logger.error(f"Fatal error in test suite: {str(e)}")
        raise e


if __name__ == "__main__":
    asyncio.run(main())
