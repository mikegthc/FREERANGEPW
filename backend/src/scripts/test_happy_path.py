#!/usr/bin/env python3
"""Test script to demonstrate the happy path flow."""
import asyncio
import logging
import subprocess
import sys
from pathlib import Path
from typing import Callable, TypeVar
from datetime import datetime

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, ConnectError, ConnectTimeout
from app.core.config import settings
from app.models.tracked_page import PageType, PageStatus

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Type variable for generic return type
T = TypeVar("T")


def reset_database():
    """Reset the database and recreate tables."""
    logger.info("Resetting database...")
    subprocess.run(["python", "src/scripts/reset_db.py"], check=True)
    subprocess.run(["alembic", "revision", "--autogenerate", "-m", "initial"], check=True)
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    subprocess.run(["python", "src/scripts/create_first_superuser.py"], check=True)
    logger.info("✅ Database reset complete")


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
            wait = delay * (2 ** i)  # exponential backoff
            logger.warning(f"Connection failed, retrying in {wait:.1f}s... ({e})")
            await asyncio.sleep(wait)
    raise RuntimeError("Should not reach here")


async def login(client: AsyncClient) -> dict:
    """Login and get access token."""
    response = await client.post(
        f"{BASE_URL}/login/access-token",
        data={
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        },
    )
    response.raise_for_status()
    return response.json()


async def create_tenant(client: AsyncClient, token: str) -> dict:
    """Create a new tenant."""
    unique_name = f"Test Tenant {datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    response = await client.post(
        f"{BASE_URL}/seo/tenants/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": unique_name,
            "description": "A test tenant for our happy path flow"
        },
    )
    response.raise_for_status()
    return response.json()


async def create_project(client: AsyncClient, token: str, tenant_id: int) -> dict:
    """Create a new project."""
    response = await client.post(
        f"{BASE_URL}/seo/projects/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Test Project",
            "description": "A test project for our happy path flow",
            "tenant_id": tenant_id,
        },
    )
    response.raise_for_status()
    return response.json()


async def create_tracked_page(client: AsyncClient, token: str, project_id: int) -> dict:
    """Create a new tracked page."""
    response = await client.post(
        f"{BASE_URL}/seo/tracked-pages/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "main_url": "https://www.example.com/test-page",
            "language": "en",
            "page_type": PageType.PRODUCT,
            "status": PageStatus.ACTIVE,
            "project_id": project_id,
        },
    )
    response.raise_for_status()
    return response.json()


async def create_brief(client: AsyncClient, token: str, tracked_page_id: int) -> dict:
    """Create a new SEO brief."""
    response = await client.post(
        f"{BASE_URL}/seo/briefs/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Initial SEO Optimization Brief",
            "tracked_page_id": tracked_page_id,
        },
    )
    response.raise_for_status()
    return response.json()


async def create_brief_section(
    client: AsyncClient, token: str, brief_id: int
) -> dict:
    """Create a section in the brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-sections/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "brief_id": brief_id,
            "name": "overview",
            "content": """
            # Overview
            
            This page needs optimization for the following aspects:
            1. Meta title and description
            2. Content structure
            3. Internal linking
            4. Image optimization
            5. Page speed
            """,
            "display": True,
        },
    )
    response.raise_for_status()
    return response.json()


async def create_keyword(client: AsyncClient, token: str, tenant_id: int) -> dict:
    """Create a keyword."""
    response = await client.post(
        f"{BASE_URL}/seo/keywords/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "tenant_id": tenant_id,
            "keyword_text": "digital insurance innovation",
        },
    )
    response.raise_for_status()
    return response.json()


async def create_brief_keyword(
    client: AsyncClient,
    token: str,
    brief_id: int,
    keyword_id: int,
) -> dict:
    """Associate a keyword with a brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-keywords/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "brief_id": brief_id,
            "keyword_id": keyword_id,
            "volume": 1000,
            "kd": 45,
            "score": 0.85,
            "suggested": True,
            "ai_suggested": True,
            "competitor_usage": {
                "top_10_count": 8,
                "avg_position": 2.5,
            },
        },
    )
    response.raise_for_status()
    return response.json()


async def add_comment(
    client: AsyncClient,
    token: str,
    target_type: str,
    target_id: int,
    text: str,
) -> dict:
    """Add a comment to any target."""
    response = await client.post(
        f"{BASE_URL}/seo/comments/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "target_type": target_type,
            "target_id": target_id,
            "text": text,
        },
    )
    response.raise_for_status()
    return response.json()


async def main():
    """Run the happy path test flow."""
    try:
        # Reset database first
        reset_database()

        async with AsyncClient() as client:
            # 1. Login (with retry)
            logger.info("Logging in as admin...")
            auth_data = await with_retry(login, client)
            access_token = auth_data["access_token"]
            logger.info("✅ Login successful")

            # 2. Create tenant
            logger.info("Creating tenant...")
            tenant = await create_tenant(client, access_token)
            logger.info(f"✅ Tenant created with ID: {tenant['id']}")

            # 3. Create project
            logger.info("Creating project...")
            project = await create_project(client, access_token, tenant["id"])
            logger.info(f"✅ Project created with ID: {project['id']}")

            # 4. Create tracked page
            logger.info("Creating tracked page...")
            page = await create_tracked_page(client, access_token, project["id"])
            logger.info(f"✅ Tracked page created with ID: {page['id']}")

            # 5. Create brief
            logger.info("Creating SEO brief...")
            brief = await create_brief(client, access_token, page["id"])
            logger.info(f"✅ Brief created with ID: {brief['id']}")

            # 6. Create brief section
            logger.info("Creating brief section...")
            section = await create_brief_section(client, access_token, brief["id"])
            logger.info(f"✅ Brief section created with ID: {section['id']}")

            # 7. Create keyword
            logger.info("Creating keyword...")
            keyword = await create_keyword(client, access_token, tenant["id"])
            logger.info(f"✅ Keyword created with ID: {keyword['id']}")

            # 8. Associate keyword with brief
            logger.info("Creating brief keyword association...")
            brief_keyword = await create_brief_keyword(
                client, access_token, brief["id"], keyword["id"]
            )
            logger.info(f"✅ Brief keyword created with ID: {brief_keyword['id']}")

            # 9. Add comments
            logger.info("Adding comments...")
            await add_comment(
                client,
                access_token,
                "brief",
                brief["id"],
                "This brief needs more competitor analysis",
            )
            await add_comment(
                client,
                access_token,
                "section",
                section["id"],
                "Good overview, but let's add more specific action items",
            )
            logger.info("✅ Comments added successfully")

            logger.info("🎉 Happy path test completed successfully!")

    except Exception as e:
        logger.error(f"Error in happy path test: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main()) 