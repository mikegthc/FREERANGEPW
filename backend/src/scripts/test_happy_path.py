#!/usr/bin/env python3
"""Test script to demonstrate the happy path flow."""
import asyncio
import logging
import sys
from pathlib import Path
from typing import Callable, TypeVar
from datetime import datetime

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, ConnectError, ConnectTimeout
from app.core.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Type variable for generic return type
T = TypeVar("T")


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
            "status": "active",
            "project_id": project_id,
            "kpi_data": {
                "target_keywords": ["insurance", "digital", "innovation"],
                "target_position": 1,
            },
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
            "recommendations": """
            1. Add more relevant keywords to meta title and description
            2. Improve content structure with proper H1-H6 hierarchy
            3. Add more internal links to related content
            4. Optimize images with alt text and descriptive filenames
            5. Improve page load speed by optimizing assets
            """,
            "tracked_page_id": tracked_page_id,
            "seo_analysis": {
                "current_position": 15,
                "keyword_density": 2.5,
                "meta_score": 85,
                "content_score": 92,
                "technical_score": 88,
            },
        },
    )
    response.raise_for_status()
    return response.json()


async def main():
    """Run the happy path test flow."""
    try:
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

            logger.info("🎉 Happy path test completed successfully!")

    except Exception as e:
        logger.error(f"Error in happy path test: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main()) 