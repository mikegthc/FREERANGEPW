#!/usr/bin/env python3
"""Test script to demonstrate the SERP search business flow."""
import asyncio
import logging
import sys
from pathlib import Path

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient
from sqlalchemy import select
from arq.connections import RedisSettings, create_pool

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot

logging.basicConfig(level=logging.INFO)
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

# Add new test data for error scenarios
TEST_BRIEF_ERROR = {
    "title": "Invalid Brief - Empty Keyword",
    "description": "This brief should fail due to empty keyword",
    "status": "draft",
    "priority": 1,
    "project_id": None,  # Will be set during test
    "focus_keyword": "",  # Invalid empty keyword
    "country": "de",
    "language": "de"
}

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

async def process_brief(client: AsyncClient, token: dict, brief_id: int) -> dict:
    """Process a brief through the content analysis pipeline."""
    response = await client.post(
        f"{BASE_URL}/seo/briefs/{brief_id}/process",
        headers={"Authorization": f"Bearer {token['access_token']}"}
    )
    response.raise_for_status()
    return response.json()

async def wait_for_serp_results(brief_id: int, timeout: int = 60) -> tuple[bool, list[int]]:
    """Wait for SERP results to be available in the database."""
    async with async_session() as session:
        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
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
            
            await asyncio.sleep(2)  # Wait before checking again
            
        logger.error(f"Timeout waiting for SERP results for brief {brief_id}")
        return False, []

async def wait_for_competitor_scraping(competitor_page_ids: list[int], timeout: int = 60) -> bool:
    """Wait for competitor page scraping to complete."""
    async with async_session() as session:
        start_time = asyncio.get_event_loop().time()
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Check if we have snapshots for all competitor pages
            all_completed = True
            for comp_id in competitor_page_ids:
                stmt = select(CompetitorSnapshot).where(
                    CompetitorSnapshot.competitor_page_id == comp_id
                )
                result = await session.execute(stmt)
                snapshot = result.scalar_one_or_none()
                
                if not snapshot:
                    all_completed = False
                    logger.debug(f"No snapshot yet for competitor page {comp_id}")
                    break
                elif snapshot.status == "error":
                    logger.warning(f"Scraping failed for competitor page {comp_id}: {snapshot.error_message}")
                else:
                    logger.info(f"Snapshot completed for competitor page {comp_id}")
            
            if all_completed:
                return True
            
            await asyncio.sleep(2)  # Wait before checking again
        
        logger.error(f"Timeout waiting for competitor page scraping")
        return False

async def main():
    """Run the business flow test."""
    try:
        async with AsyncClient(base_url=BASE_URL, follow_redirects=True) as client:
            # Login as admin
            logger.info("Logging in as admin...")
            auth_data = await login(client)
            logger.info("✅ Login successful")

            # Create tenant
            logger.info("Creating tenant...")
            tenant = await create_tenant(client, auth_data, TEST_TENANT)
            logger.info(f"✅ Tenant created with ID: {tenant['id']}")

            # Update project data with tenant ID
            TEST_PROJECT["tenant_id"] = tenant["id"]

            # Create project
            logger.info("Creating project...")
            project = await create_project(client, auth_data, TEST_PROJECT)
            logger.info(f"✅ Project created with ID: {project['id']}")

            # Update page data with tenant ID
            TEST_PAGE["tenant_id"] = tenant["id"]

            # Create tracked page
            logger.info("Creating tracked page...")
            page = await create_tracked_page(client, auth_data, TEST_PAGE)
            logger.info(f"✅ Tracked page created with ID: {page['id']}")

            # Update brief data with project ID
            TEST_BRIEF["project_id"] = project["id"]

            # Create brief
            logger.info("Creating brief...")
            brief = await create_brief(client, auth_data, TEST_BRIEF)
            logger.info(f"✅ Brief created with ID: {brief['id']}")

            # Associate tracked page with brief
            logger.info("Associating tracked page with brief...")
            response = await client.put(
                f"{BASE_URL}/seo/tracked-pages/{page['id']}/",
                headers={"Authorization": f"Bearer {auth_data['access_token']}"},
                json={"brief_id": brief["id"]},
            )
            response.raise_for_status()
            logger.info(f"✅ Associated tracked page {page['id']} with brief {brief['id']}")

            # Test 1: Initial Processing (already done)
            logger.info("\n=== Test 1: Initial Brief Processing ===")
            brief_result = await process_brief(client, auth_data, brief["id"])
            logger.info(f"✅ Brief processing started with status: {brief_result['status']}")

            # Wait for SERP results and get competitor page IDs
            logger.info("Waiting for SERP results...")
            serp_success, competitor_page_ids = await wait_for_serp_results(brief["id"])
            if not serp_success:
                logger.error("❌ Failed to get SERP results in time")
                return
            logger.info("✅ SERP results successfully processed")

            # Wait for competitor page scraping to complete
            logger.info("Waiting for competitor page scraping to complete...")
            if await wait_for_competitor_scraping(competitor_page_ids):
                logger.info("✅ All competitor pages successfully scraped")
            else:
                logger.error("❌ Failed to scrape all competitor pages in time")

            # Test 2: Reprocess Same Brief (should skip recent snapshots)
            logger.info("\n=== Test 2: Testing 3-Month Snapshot Age Check ===")
            logger.info("Processing brief again immediately...")
            reprocess_result = await process_brief(client, auth_data, brief["id"])
            logger.info(f"✅ Brief reprocessing result: {reprocess_result}")

            # Test 3: Error Handling with Invalid Brief
            logger.info("\n=== Test 3: Testing Error Handling ===")
            # Update project ID in error test data
            TEST_BRIEF_ERROR["project_id"] = project["id"]
            
            # Create invalid brief
            logger.info("Creating invalid brief...")
            try:
                error_brief = await create_brief(client, auth_data, TEST_BRIEF_ERROR)
                logger.info(f"Created invalid brief with ID: {error_brief['id']}")
                
                # Try to process invalid brief
                logger.info("Attempting to process invalid brief...")
                error_result = await process_brief(client, auth_data, error_brief["id"])
                logger.info(f"Invalid brief processing result: {error_result}")
            except Exception as e:
                logger.info(f"✅ Expected error caught: {str(e)}")

            # Test 4: Verify Brief Metadata
            logger.info("\n=== Test 4: Verifying Brief Metadata ===")
            response = await client.get(
                f"{BASE_URL}/seo/briefs/{brief['id']}",
                headers={"Authorization": f"Bearer {auth_data['access_token']}"}
            )
            response.raise_for_status()
            brief_data = response.json()
            
            logger.info("Brief metadata:")
            logger.info(f"Status: {brief_data['status']}")
            logger.info(f"Process stats: {brief_data.get('brief_metadata', {}).get('last_process_stats', {})}")

            # Test 5: Verify Competitor Snapshots
            logger.info("\n=== Test 5: Verifying Competitor Snapshots ===")
            async with async_session() as session:
                for comp_id in competitor_page_ids:
                    stmt = select(CompetitorSnapshot).where(
                        CompetitorSnapshot.competitor_page_id == comp_id
                    ).order_by(CompetitorSnapshot.scraped_at.desc())
                    result = await session.execute(stmt)
                    snapshots = result.scalars().all()
                    
                    logger.info(f"\nCompetitor {comp_id} snapshots:")
                    for snapshot in snapshots:
                        logger.info(
                            f"Scraped at: {snapshot.scraped_at}, "
                            f"Status: {snapshot.status}, "
                            f"Content length: {len(snapshot.raw_html)}"
                        )

    except Exception as e:
        logger.error(f"Error in business flow test: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main()) 