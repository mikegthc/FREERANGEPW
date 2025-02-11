#!/usr/bin/env python3
"""Test script to demonstrate the happy path flow."""
import asyncio
import logging
import subprocess
import sys
from pathlib import Path
from typing import Callable, TypeVar, List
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

# Test Data
TEST_TENANTS = [
    {
        "name": "Digital Insurance Co",
        "description": "Insurance company focusing on digital transformation"
    },
    {
        "name": "TechRetail Solutions",
        "description": "E-commerce technology solutions provider"
    }
]

TEST_PROJECTS = [
    {
        "name": "Insurance Products",
        "description": "Main insurance product pages optimization"
    },
    {
        "name": "Insurance Blog",
        "description": "Insurance industry insights and articles"
    }
]

TEST_PAGES = [
    {
        "main_url": "https://example.com/car-insurance",
        "language": "en",
        "page_type": PageType.PRODUCT,
        "status": PageStatus.ACTIVE,
        "meta_title": "Car Insurance | Digital Insurance Co",
        "meta_description": "Get the best car insurance quotes online. Comprehensive coverage at competitive rates."
    },
    {
        "main_url": "https://example.com/home-insurance",
        "language": "en",
        "page_type": PageType.PRODUCT,
        "status": PageStatus.ACTIVE,
        "meta_title": "Home Insurance | Digital Insurance Co",
        "meta_description": "Protect your home with our comprehensive insurance coverage. Get a quote today."
    }
]

TEST_BRIEFS = [
    {
        "title": "Car Insurance Page Optimization",
        "sections": [
            {
                "name": "overview",
                "content": """
                # Car Insurance Page Optimization Brief
                
                ## Current Performance
                - Current Position: #8 for main keyword
                - CTR: 2.3%
                - Bounce Rate: 65%
                
                ## Optimization Goals
                1. Improve ranking for "car insurance quotes online"
                2. Increase CTR to 4%
                3. Reduce bounce rate to 45%
                
                ## Key Recommendations
                1. Update meta title and description
                2. Add customer testimonials
                3. Improve page load speed
                4. Add more relevant internal links
                5. Optimize for featured snippets
                """,
                "display": True
            },
            {
                "name": "competitive_analysis",
                "content": """
                # Competitive Analysis
                
                ## Top Competitors
                1. BigInsure.com
                2. QuickInsurance.net
                3. SafeDrive.com
                
                ## Key Differentiators to Highlight
                1. 24/7 claims processing
                2. Mobile app integration
                3. Pay-per-mile options
                """,
                "display": True
            }
        ]
    }
]

TEST_KEYWORDS = [
    {
        "keyword_text": "car insurance quotes online",
        "volume": 110000,
        "kd": 67,
        "cpc": 15.50
    },
    {
        "keyword_text": "cheap car insurance",
        "volume": 90000,
        "kd": 72,
        "cpc": 18.20
    }
]

async def reset_database():
    """Reset the database and recreate tables."""
    logger.info("Resetting database...")
    
    # Reset database using async operations
    subprocess.run(["python", "src/scripts/reset_db.py"], check=True)
    
    # Run migrations using async-compatible commands
    subprocess.run(["alembic", "upgrade", "head"], check=True)
    
    # Create superuser using async script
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

async def verify_entity(client: AsyncClient, token: str, endpoint: str, entity_id: int) -> bool:
    """Verify that an entity exists and is accessible."""
    try:
        response = await client.get(
            f"{BASE_URL}/{endpoint}/{entity_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        response.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"Failed to verify entity at {endpoint}/{entity_id}: {e}")
        return False

async def create_tenant(client: AsyncClient, token: str, tenant_data: dict) -> dict:
    """Create a new tenant."""
    unique_name = f"{tenant_data['name']} {datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    response = await client.post(
        f"{BASE_URL}/seo/tenants/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": unique_name,
            "description": tenant_data["description"]
        },
    )
    response.raise_for_status()
    tenant = response.json()
    
    # Verify tenant was created
    if not await verify_entity(client, token, "seo/tenants", tenant["id"]):
        raise RuntimeError(f"Failed to verify tenant {tenant['id']}")
    
    return tenant

async def create_project(client: AsyncClient, token: str, tenant_id: int, project_data: dict) -> dict:
    """Create a new project."""
    response = await client.post(
        f"{BASE_URL}/seo/projects/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": project_data["name"],
            "description": project_data["description"],
            "tenant_id": tenant_id,
        },
    )
    response.raise_for_status()
    project = response.json()
    
    # Verify project was created
    if not await verify_entity(client, token, "seo/projects", project["id"]):
        raise RuntimeError(f"Failed to verify project {project['id']}")
    
    return project

async def create_tracked_page(client: AsyncClient, token: str, project_id: int, page_data: dict) -> dict:
    """Create a new tracked page."""
    response = await client.post(
        f"{BASE_URL}/seo/tracked-pages/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            **page_data,
            "project_id": project_id,
        },
    )
    response.raise_for_status()
    page = response.json()
    
    # Verify page was created
    if not await verify_entity(client, token, "seo/tracked-pages", page["id"]):
        raise RuntimeError(f"Failed to verify tracked page {page['id']}")
    
    return page

async def create_brief(client: AsyncClient, token: str, tracked_page_id: int, brief_data: dict) -> dict:
    """Create a new SEO brief with sections."""
    # Create the brief
    response = await client.post(
        f"{BASE_URL}/seo/briefs/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": brief_data["title"],
            "tracked_page_id": tracked_page_id,
        },
    )
    response.raise_for_status()
    brief = response.json()
    
    # Verify brief was created
    if not await verify_entity(client, token, "seo/briefs", brief["id"]):
        raise RuntimeError(f"Failed to verify brief {brief['id']}")
    
    # Create sections
    for section in brief_data["sections"]:
        await create_brief_section(client, token, brief["id"], section)
    
    return brief

async def create_brief_section(
    client: AsyncClient, token: str, brief_id: int, section_data: dict
) -> dict:
    """Create a section in the brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-sections/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "brief_id": brief_id,
            **section_data,
        },
    )
    response.raise_for_status()
    section = response.json()
    
    # Verify section was created
    if not await verify_entity(client, token, "seo/brief-sections", section["id"]):
        raise RuntimeError(f"Failed to verify brief section {section['id']}")
    
    return section

async def create_keyword(client: AsyncClient, token: str, tenant_id: int, keyword_data: dict) -> dict:
    """Create a keyword."""
    response = await client.post(
        f"{BASE_URL}/seo/keywords/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "tenant_id": tenant_id,
            **keyword_data,
        },
    )
    response.raise_for_status()
    keyword = response.json()
    
    # Verify keyword was created
    if not await verify_entity(client, token, "seo/keywords", keyword["id"]):
        raise RuntimeError(f"Failed to verify keyword {keyword['id']}")
    
    return keyword

async def create_brief_keyword(
    client: AsyncClient,
    token: str,
    brief_id: int,
    keyword_id: int,
    volume: int,
    kd: float,
) -> dict:
    """Associate a keyword with a brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-keywords/",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "brief_id": brief_id,
            "keyword_id": keyword_id,
            "volume": volume,
            "kd": kd,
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

async def main():
    """Run the happy path test flow."""
    try:
        # Reset database first
        await reset_database()

        async with AsyncClient() as client:
            # 1. Login (with retry)
            logger.info("Logging in as admin...")
            auth_data = await with_retry(login, client)
            access_token = auth_data["access_token"]
            logger.info("✅ Login successful")

            # 2. Create tenant
            logger.info("Creating tenant...")
            tenant = await create_tenant(client, access_token, TEST_TENANTS[0])
            logger.info(f"✅ Tenant created with ID: {tenant['id']}")

            # 3. Create projects
            logger.info("Creating projects...")
            projects = []
            for project_data in TEST_PROJECTS:
                project = await create_project(client, access_token, tenant["id"], project_data)
                projects.append(project)
                logger.info(f"✅ Project created with ID: {project['id']}")

            # 4. Create tracked pages
            logger.info("Creating tracked pages...")
            pages = []
            for page_data in TEST_PAGES:
                page = await create_tracked_page(client, access_token, projects[0]["id"], page_data)
                pages.append(page)
                logger.info(f"✅ Tracked page created with ID: {page['id']}")

            # 5. Create keywords
            logger.info("Creating keywords...")
            keywords = []
            for keyword_data in TEST_KEYWORDS:
                keyword = await create_keyword(client, access_token, tenant["id"], keyword_data)
                keywords.append(keyword)
                logger.info(f"✅ Keyword created with ID: {keyword['id']}")

            # 6. Create brief with sections
            logger.info("Creating brief with sections...")
            brief = await create_brief(client, access_token, pages[0]["id"], TEST_BRIEFS[0])
            logger.info(f"✅ Brief created with ID: {brief['id']}")

            # 7. Associate keywords with brief
            logger.info("Creating brief keyword associations...")
            for keyword in keywords:
                brief_keyword = await create_brief_keyword(
                    client,
                    access_token,
                    brief["id"],
                    keyword["id"],
                    keyword["volume"],
                    keyword["kd"]
                )
                logger.info(f"✅ Brief keyword created with ID: {brief_keyword['id']}")

            logger.info("🎉 Happy path test completed successfully!")

    except Exception as e:
        logger.error(f"Error in happy path test: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 