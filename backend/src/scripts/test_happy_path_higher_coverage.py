#!/usr/bin/env python3
"""Extended test script to demonstrate a more complete SEO Manager flow/happy path."""
import asyncio
import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Callable, TypeVar

# Add src directory to Python path
src_path = str(Path(__file__).parent.parent)
sys.path.insert(0, src_path)

import httpx
from httpx import AsyncClient, ConnectError, ConnectTimeout
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.models.enums import PageType, PageStatus, LanguageEnum

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

T = TypeVar("T")

# -------------------------------------------------------------------------------------------
# TEST DATA
# -------------------------------------------------------------------------------------------
TEST_TENANT = {
    "name": "Digital Insurance Co",
    "description": "Insurance company focusing on digital transformation"
}

TEST_PROJECT = {
    "name": "Insurance Products",
    "description": "Main insurance product pages optimization",
    "tenant_id": None  # will fill in once tenant is created
}

TEST_PAGE = {
    "main_url": "https://example.com/car-insurance",
    "language": LanguageEnum.EN,
    "page_type": PageType.PRODUCT,
    "status": PageStatus.ACTIVE,
    "kpi_data": {
        "meta_title": "Car Insurance | Digital Insurance Co",
        "meta_description": "Get the best car insurance quotes. Comprehensive coverage at competitive rates."
    },
    "brief_id": None,      # will fill in once brief is created
    "project_id": None     # will fill in once project is created
}

TEST_BRIEF = {
    "title": "Car Insurance Page Optimization",
    "description": "Comprehensive SEO optimization plan for car insurance page",
    "status": "draft",
    "priority": 1,
    "project_id": None,  # will fill in
}

TEST_BRIEF_SECTION = {
    "name": "overview",
    "content": """
    # Car Insurance Page Optimization Brief
    This is a detailed overview of what needs to be done, including goals and timeline.
    """,
    "display": True
}

TEST_KEYWORD = {
    "keyword_text": "car insurance quotes online",
    "language": "en",  # from LanguageEnum, but sending string
    "volume": 110000,
    "kd": 67,
    "score": 0.78,
    "suggested": True,
    "ai_suggested": False,
    "competitor_usage": {
        "top_10_count": 8,
        "avg_position": 2.5
    }
}

TEST_SERP_QUERY = {
    "project_id": None,   # will fill in
    "search_engine": "google",
    "query": "car insurance quotes online",
    "location": "United States",
    "competitor_count": 3,
    "scraped_at": datetime.utcnow().isoformat(),
}

TEST_SERP_ENTRY = {
    "serp_query_id": None,  # will fill in
    "rank": 1,
    "url": "https://competitor.com/car-insurance",
    "domain": "competitor.com",
    "snippet": "Competitor snippet for car insurance..."
}

TEST_SNAPSHOT = {
    "tracked_page_id": None,  # will fill in
    "url": "https://example.com/car-insurance",
    "content_hash": "e3b0c44298fc1c149afbf4c8996fb924...dummyhash...",  # Just a dummy 64-length string
    "raw_html": "<html><body><h1>Car Insurance Title</h1></body></html>",
    "page_metadata": {"title": "Car Insurance Title", "description": "Best car insurance coverage."},
    "scraped_at": datetime.utcnow().isoformat(),
}

TEST_SNAPSHOT_HEADING = {
    "snapshot_id": None,  # will fill in
    "level": 1,
    "text": "Car Insurance Title",
    "position": 0
}

TEST_METRICS = {
    "tracked_page_id": None,  # will fill in
    "timeframe_start": datetime.utcnow().isoformat(),
    "timeframe_end": datetime.utcnow().isoformat(),
    "metrics": {
        "organic_traffic": 1000,
        "bounce_rate": 50.0,
        "avg_time_on_page": 80,
        "conversion_rate": 2.5,
        "page_speed_score": 85
    },
    "insights": "Traffic improved by 10% from last month."
}

# -------------------------------------------------------------------------------------------
# SETUP & RESET
# -------------------------------------------------------------------------------------------
async def reset_database():
    """
    Reset the database, re-run migrations, and create the superuser.
    """
    logger.info("Resetting database...")

    subprocess.run(["poetry", "run", "python", "src/scripts/reset_db.py"], check=True)
    subprocess.run(["poetry", "run", "alembic", "revision", "--autogenerate", "-m", "initial"], check=True)
    subprocess.run(["poetry", "run", "alembic", "upgrade", "head"], check=True)
    await asyncio.sleep(1)
    subprocess.run(["poetry", "run", "python", "src/scripts/create_first_superuser.py"], check=True)

    logger.info("Database has been reset and superuser created.")


# -------------------------------------------------------------------------------------------
# RETRY & UTIL
# -------------------------------------------------------------------------------------------
async def with_retry(
    func: Callable[..., T],
    *args,
    max_retries: int = 5,
    delay: float = 1.0,
    **kwargs,
) -> T:
    """Retry a function with exponential backoff."""
    for i in range(max_retries):
        try:
            return await func(*args, **kwargs)
        except (ConnectError, ConnectTimeout) as e:
            if i == max_retries - 1:
                raise
            wait = delay * (2 ** i)
            logger.warning(f"Connection failed, retrying in {wait:.1f}s... ({e})")
            await asyncio.sleep(wait)
    raise RuntimeError("Should not reach here")


async def verify_entity(client: AsyncClient, token: str, endpoint: str, entity_id: int):
    """Verify that an entity exists (status code 200)."""
    r = await client.get(
        f"{BASE_URL}/{endpoint}/{entity_id}",
        headers={"Authorization": f"Bearer {token}"}
    )
    r.raise_for_status()
    return r.json()


# -------------------------------------------------------------------------------------------
# LOGIN
# -------------------------------------------------------------------------------------------
async def login(client: AsyncClient) -> dict:
    """
    Login as the ADMIN_EMAIL / ADMIN_PASSWORD from environment,
    returns the dict with tokens {access_token, refresh_token, token_type}.
    """
    response = await client.post(
        f"{BASE_URL}/login/access-token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "password",
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        },
    )
    response.raise_for_status()
    return response.json()


# -------------------------------------------------------------------------------------------
# MAIN HAPPY-PATH (EXTENDED)
# -------------------------------------------------------------------------------------------
async def main():
    try:
        # 1) Reset DB & create superuser
        await reset_database()

        # 2) Start httpx client
        async with AsyncClient() as client:
            # 3) Login
            logger.info("Logging in...")
            auth_data = await login(client)
            logger.info(f"Logged in successfully, got tokens.")
            access_token = auth_data["access_token"]

            # 4) Create tenant
            logger.info("Creating tenant...")
            r_tenant = await client.post(
                f"{BASE_URL}/seo/tenants/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_TENANT
            )
            r_tenant.raise_for_status()
            tenant_data = r_tenant.json()
            logger.info(f"Tenant created with id={tenant_data['id']}")

            # 5) Create project
            TEST_PROJECT["tenant_id"] = tenant_data["id"]
            r_proj = await client.post(
                f"{BASE_URL}/seo/projects/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_PROJECT
            )
            r_proj.raise_for_status()
            project_data = r_proj.json()
            logger.info(f"Project created with id={project_data['id']}")

            # 6) Create brief
            TEST_BRIEF["project_id"] = project_data["id"]
            r_brief = await client.post(
                f"{BASE_URL}/seo/briefs/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_BRIEF
            )
            r_brief.raise_for_status()
            brief_data = r_brief.json()
            logger.info(f"Brief created with id={brief_data['id']}")

            # 7) Create brief section
            TEST_BRIEF_SECTION["brief_id"] = brief_data["id"]
            r_section = await client.post(
                f"{BASE_URL}/seo/brief-sections/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_BRIEF_SECTION
            )
            r_section.raise_for_status()
            section_data = r_section.json()
            logger.info(f"Brief section created with id={section_data['id']}")

            # 8) Create tracked page
            TEST_PAGE["brief_id"] = brief_data["id"]
            TEST_PAGE["project_id"] = project_data["id"]
            r_page = await client.post(
                f"{BASE_URL}/seo/tracked-pages/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_PAGE
            )
            r_page.raise_for_status()
            tracked_page_data = r_page.json()
            logger.info(f"Tracked page created with id={tracked_page_data['id']}")

            # 9) Create a keyword
            logger.info("Creating a keyword...")
            # This endpoint is at /keywords not /seo/keywords in your code.
            # But from your posted code, it's included in `/seo/__init__.py`
            # which includes `keyword_router`. So we use /seo/keywords.
            r_kw = await client.post(
                f"{BASE_URL}/seo/keywords",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_KEYWORD
            )
            r_kw.raise_for_status()
            keyword_data = r_kw.json()
            logger.info(f"Keyword created with id={keyword_data['id']}")

            # 10) Associate the keyword with the brief
            logger.info("Associating the keyword with the brief (BriefKeyword) ...")
            brief_kw_body = {
                "brief_id": brief_data["id"],
                "keyword_id": keyword_data["id"],
                "volume": TEST_KEYWORD["volume"],
                "kd": TEST_KEYWORD["kd"],
                "score": TEST_KEYWORD["score"],
                "suggested": TEST_KEYWORD["suggested"],
                "ai_suggested": TEST_KEYWORD["ai_suggested"],
                "competitor_usage": TEST_KEYWORD["competitor_usage"]
            }
            r_brief_kw = await client.post(
                f"{BASE_URL}/seo/brief-keywords/",
                headers={"Authorization": f"Bearer {access_token}"},
                json=brief_kw_body
            )
            r_brief_kw.raise_for_status()
            brief_kw_data = r_brief_kw.json()
            logger.info(f"BriefKeyword created with id={brief_kw_data['id']}")

            # 11) Create a SERP query
            logger.info("Creating a SERP query for the project...")
            TEST_SERP_QUERY["project_id"] = project_data["id"]
            r_query = await client.post(
                f"{BASE_URL}/serp-queries",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_SERP_QUERY
            )
            r_query.raise_for_status()
            serp_query_data = r_query.json()
            logger.info(f"SERP query created with id={serp_query_data['id']}")

            # 12) Create a SERP entry
            logger.info("Creating a SERP entry for the new SERP query...")
            TEST_SERP_ENTRY["serp_query_id"] = serp_query_data["id"]
            r_entry = await client.post(
                f"{BASE_URL}/serp-entries",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_SERP_ENTRY
            )
            r_entry.raise_for_status()
            serp_entry_data = r_entry.json()
            logger.info(f"SERP entry created with id={serp_entry_data['id']}")

            # 13) Create a snapshot
            logger.info("Creating a PageSnapshot for our tracked page...")
            TEST_SNAPSHOT["tracked_page_id"] = tracked_page_data["id"]
            r_snap = await client.post(
                f"{BASE_URL}/snapshots",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_SNAPSHOT
            )
            r_snap.raise_for_status()
            snapshot_data = r_snap.json()
            logger.info(f"Snapshot created with id={snapshot_data['id']}")

            # 14) Create a snapshot heading
            logger.info("Creating a SnapshotHeading for the new snapshot...")
            TEST_SNAPSHOT_HEADING["snapshot_id"] = snapshot_data["id"]
            r_heading = await client.post(
                f"{BASE_URL}/snapshot-headings",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_SNAPSHOT_HEADING
            )
            r_heading.raise_for_status()
            heading_data = r_heading.json()
            logger.info(f"SnapshotHeading created with id={heading_data['id']}")

            # 15) Create a performance metrics record
            logger.info("Creating performance metrics for our tracked page...")
            TEST_METRICS["tracked_page_id"] = tracked_page_data["id"]
            r_metrics = await client.post(
                f"{BASE_URL}/metrics",
                headers={"Authorization": f"Bearer {access_token}"},
                json=TEST_METRICS
            )
            r_metrics.raise_for_status()
            metrics_data = r_metrics.json()
            logger.info(f"Performance metrics created with id={metrics_data['id']}")

            # 17) Try updating something. For example, updating the Brief title
            logger.info("Updating the Brief's title from 'Car Insurance Page Optimization' to 'Car Insurance SEO'...")
            update_body = { "title": "Car Insurance SEO" }
            r_update_brief = await client.put(
                f"{BASE_URL}/seo/briefs/{brief_data['id']}",
                headers={"Authorization": f"Bearer {access_token}"},
                json=update_body
            )
            r_update_brief.raise_for_status()
            updated_brief = r_update_brief.json()
            if updated_brief["title"] != "Car Insurance SEO":
                raise RuntimeError("Brief title was not updated properly!")

            logger.info("Brief updated successfully.")

            # 18) (Optional) Soft-delete that tracked page or brief to confirm the DELETE
            logger.info("Deleting the tracked page to confirm soft-delete works...")
            r_delete_page = await client.delete(
                f"{BASE_URL}/seo/tracked-pages/{tracked_page_data['id']}",
                headers={"Authorization": f"Bearer {access_token}"}
            )
            r_delete_page.raise_for_status()
            deleted_page_data = r_delete_page.json()
            logger.info(f"Tracked page is now soft-deleted with id={deleted_page_data['id']}")

            # Done!
            logger.info("✅ Extended SEO manager flow completed successfully!")

    except Exception as e:
        logger.error(f"Error in extended SEO manager test: {str(e)}")
        raise e


if __name__ == "__main__":
    asyncio.run(main())
