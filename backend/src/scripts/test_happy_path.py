#!/usr/bin/env python3
"""Test script to demonstrate the happy path flow."""
import asyncio
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Callable, TypeVar

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, ConnectError, ConnectTimeout
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.db.database import local_session
from src.app.crud.crud_users import crud_users
from src.app.models import Project, Tenant, User
from src.app.models.enums import (
    PageType,
    PageStatus,
    LanguageEnum,
)
from src.app.models.seo import (
    TrackedPage,
    Brief,
    BriefSection,
    Keyword,
    BriefKeyword
)
from src.app.schemas.user import UserCreate

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Test Data
TEST_TENANTS = [
    {
        "name": "Digital Insurance Co",
        "description": "Insurance company focusing on digital transformation",
        "domain": "digitalinsurance.example.com"
    },
    {
        "name": "TechRetail Solutions",
        "description": "E-commerce technology solutions provider",
        "domain": "techretail.example.com"
    }
]

TEST_PROJECTS = [
    {
        "name": "Insurance Products",
        "description": "Main insurance product pages optimization",
        "tenant_id": None  # Will be set during test
    },
    {
        "name": "Insurance Blog",
        "description": "Insurance industry insights and articles",
        "tenant_id": None  # Will be set during test
    }
]

TEST_PAGES = [
    {
        "main_url": "https://example.com/car-insurance",
        "language": LanguageEnum.EN,
        "page_type": PageType.PRODUCT,
        "status": PageStatus.ACTIVE,
        "title": "Car Insurance",
        "description": "Get the best car insurance quotes online.",
        "kpi_data": {
            "meta_title": "Car Insurance | Digital Insurance Co",
            "meta_description": "Get the best car insurance quotes online. Comprehensive coverage at competitive rates."
        }
    },
    {
        "main_url": "https://example.com/home-insurance",
        "language": LanguageEnum.EN,
        "page_type": PageType.PRODUCT,
        "status": PageStatus.ACTIVE,
        "title": "Home Insurance",
        "description": "Protect your home with our comprehensive insurance coverage.",
        "kpi_data": {
            "meta_title": "Home Insurance | Digital Insurance Co",
            "meta_description": "Protect your home with our comprehensive insurance coverage. Get a quote today."
        }
    }
]

TEST_BRIEFS = [
    {
        "title": "Car Insurance Page Optimization",
        "description": "Comprehensive SEO optimization plan for car insurance page",
        "status": "draft",
        "priority": 1,
        "project_id": None,  # Will be set during test
    }
]

TEST_BRIEF_SECTIONS = [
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

TEST_KEYWORDS = [
    {
        "keyword_text": "car insurance quotes online",
        "language": LanguageEnum.EN,
        "volume": 110000,
        "kd": 67,
        "competitor_usage": {
            "top_10_count": 8,
            "avg_position": 2.5
        }
    },
    {
        "keyword_text": "cheap car insurance",
        "language": LanguageEnum.EN,
        "volume": 90000,
        "kd": 72,
        "competitor_usage": {
            "top_10_count": 9,
            "avg_position": 1.8
        }
    }
]

T = TypeVar('T')

async def reset_database():
    """Reset the database and recreate tables."""
    logger.info("Resetting database...")
    
    try:
        # Reset database using the improved reset script
        subprocess.run(["poetry", "run", "python", "src/scripts/reset_db.py"], check=True)
        
        # Create superuser using async script
        subprocess.run(["poetry", "run", "python", "src/scripts/create_first_superuser.py"], check=True)
        logger.info("✅ Database reset complete")
    except subprocess.CalledProcessError as e:
        logger.error(f"Error during database reset: {e}")
        raise

async def wait_for_api_server(max_retries: int = 5, delay: float = 1.0) -> None:
    """Wait for the API server to be ready."""
    logger.info("Waiting for API server...")
    
    async with AsyncClient() as client:
        for i in range(max_retries):
            try:
                response = await client.get("http://localhost:8000/api/v1/health")
                if response.status_code == 200:
                    logger.info("✅ API server is ready")
                    return
            except Exception:
                if i == max_retries - 1:
                    logger.error("Failed to connect to API server")
                    raise
                wait = delay * (2 ** i)  # exponential backoff
                logger.warning(f"API server not ready, retrying in {wait:.1f}s...")
                await asyncio.sleep(wait)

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
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "password",
            "username": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        },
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
    unique_name = f"{tenant_data['name']} {datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    response = await client.post(
        f"{BASE_URL}/seo/tenants/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json={
            "name": unique_name,
            "description": tenant_data["description"],
            "domain": tenant_data["domain"]
        },
    )
    response.raise_for_status()
    tenant = response.json()
    
    # Verify tenant was created
    if not await verify_entity(client, token, "seo/tenants", tenant["id"]):
        raise RuntimeError(f"Failed to verify tenant {tenant['id']}")
    
    return tenant

async def create_project(client: AsyncClient, token: dict, project_data: dict) -> dict:
    """Create a new project."""
    response = await client.post(
        f"{BASE_URL}/seo/projects/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=project_data,
    )
    response.raise_for_status()
    project = response.json()
    
    # Verify project was created
    if not await verify_entity(client, token, "seo/projects", project["id"]):
        raise RuntimeError(f"Failed to verify project {project['id']}")
    
    return project

async def create_tracked_page(client: AsyncClient, token: dict, page_data: dict) -> dict:
    """Create a new tracked page."""
    response = await client.post(
        f"{BASE_URL}/seo/tracked-pages/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=page_data,
    )
    response.raise_for_status()
    page = response.json()
    
    # Verify page was created
    if not await verify_entity(client, token, "seo/tracked-pages", page["id"]):
        raise RuntimeError(f"Failed to verify tracked page {page['id']}")
    
    return page

async def create_brief(client: AsyncClient, token: dict, brief_data: dict) -> dict:
    """Create a new SEO brief with sections."""
    # Extract sections from brief data
    sections = brief_data.pop("sections", [])

    # Create brief
    response = await client.post(
        f"{BASE_URL}/seo/briefs/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=brief_data,
    )
    response.raise_for_status()
    brief = response.json()

    # Create sections
    for section_data in sections:
        section_data["brief_id"] = brief["id"]
        await create_brief_section(client, token, section_data)

    # Verify brief was created
    if not await verify_entity(client, token, "seo/briefs", brief["id"]):
        raise RuntimeError(f"Failed to verify brief {brief['id']}")

    return brief

async def create_brief_section(client: AsyncClient, token: dict, section_data: dict) -> dict:
    """Create a section in the brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-sections/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=section_data,
    )
    response.raise_for_status()
    section = response.json()
    
    # Verify section was created
    if not await verify_entity(client, token, "seo/brief-sections", section["id"]):
        raise RuntimeError(f"Failed to verify brief section {section['id']}")
    
    return section

async def create_keyword(client: AsyncClient, token: dict, keyword_data: dict) -> dict:
    """Create a keyword."""
    response = await client.post(
        f"{BASE_URL}/seo/keywords",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=keyword_data,
        follow_redirects=True
    )
    response.raise_for_status()
    keyword = response.json()
    
    # Verify keyword was created
    if not await verify_entity(client, token, "seo/keywords", keyword["id"]):
        raise RuntimeError(f"Failed to verify keyword {keyword['id']}")
    
    return keyword

async def create_brief_keyword(
    client: AsyncClient,
    token: dict,
    brief_id: int,
    keyword_id: int,
    keyword_data: dict,
) -> dict:
    """Associate a keyword with a brief."""
    response = await client.post(
        f"{BASE_URL}/seo/brief-keywords/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json={
            "brief_id": brief_id,
            "keyword_id": keyword_id,
            "volume": keyword_data["volume"],
            "kd": keyword_data["kd"],
            "score": 0.85,
            "suggested": True,
            "ai_suggested": True,
            "competitor_usage": keyword_data["competitor_usage"],
        },
    )
    response.raise_for_status()
    return response.json()

async def create_serp_query(client: AsyncClient, auth_data: dict, query_data: dict) -> dict:
    """Create a SERP query."""
    response = await client.post(
        "/api/v1/seo/serp-queries/",
        headers={"Authorization": f"Bearer {auth_data['access_token']}"},
        json=query_data,
    )
    response.raise_for_status()
    return response.json()

async def main():
    """Run the happy path test flow."""
    try:
        # Reset database and create initial superuser
        await reset_database()
        
        # Wait for API server to be ready
        await wait_for_api_server()

        # Create httpx client
        async with AsyncClient(base_url=BASE_URL) as client:
            # Login as admin
            logger.info("Logging in as admin...")
            auth_data = await login(client)
            logger.info("✅ Login successful")

            # Create tenant
            logger.info("Creating tenant...")
            tenant_data = TEST_TENANTS[0]
            tenant = await create_tenant(client, auth_data, tenant_data)
            logger.info(f"✅ Tenant created with ID: {tenant['id']}")

            # Update project data with tenant ID
            for project_data in TEST_PROJECTS:
                project_data["tenant_id"] = tenant["id"]

            # Create projects
            logger.info("Creating projects...")
            projects = []
            for project_data in TEST_PROJECTS:
                project = await create_project(client, auth_data, project_data)
                projects.append(project)
                logger.info(f"✅ Project created with ID: {project['id']}")

            # Create tracked pages
            logger.info("Creating tracked pages...")
            tracked_pages = []
            for page_data in TEST_PAGES:
                page_data["tenant_id"] = tenant["id"]  # Add tenant_id to page data
                tracked_page = await create_tracked_page(client, auth_data, page_data)
                tracked_pages.append(tracked_page)
                logger.info(f"✅ Tracked page created with ID: {tracked_page['id']}")

            # Create brief with sections
            logger.info("Creating brief with sections...")
            brief_data = TEST_BRIEFS[0]
            brief_data["project_id"] = projects[0]["id"]
            brief = await create_brief(client, auth_data, brief_data)

            # Create sections for the brief
            for section_data in TEST_BRIEF_SECTIONS:
                section_data["brief_id"] = brief["id"]
                section = await create_brief_section(client, auth_data, section_data)
                logger.info(f"✅ Brief section created with ID: {section['id']}")

            logger.info(f"✅ Brief created with ID: {brief['id']}")

            # Update only the first tracked page to associate with brief
            logger.info("Associating tracked page with brief...")
            tracked_page = tracked_pages[0]  # Only use the first tracked page
            response = await client.put(
                f"{BASE_URL}/seo/tracked-pages/{tracked_page['id']}",
                headers={
                    "Authorization": f"Bearer {auth_data['access_token']}",
                    "Content-Type": "application/json"
                },
                json={"brief_id": brief["id"]},
            )
            response.raise_for_status()
            logger.info(f"✅ Updated tracked page {tracked_page['id']} with brief {brief['id']}")

            # Create keywords
            logger.info("Creating keywords...")
            keywords = []
            for keyword_data in TEST_KEYWORDS:
                keyword = await create_keyword(client, auth_data, keyword_data)
                keywords.append(keyword)
                logger.info(f"✅ Keyword created with ID: {keyword['id']}")

            # Associate keywords with brief
            logger.info("Associating keywords with brief...")
            for keyword in keywords:
                brief_keyword = await create_brief_keyword(
                    client,
                    auth_data,
                    brief["id"],
                    keyword["id"],
                    {
                        "volume": keyword["volume"],
                        "kd": keyword["kd"],
                        "competitor_usage": keyword["competitor_usage"],
                    },
                )
                logger.info(f"✅ Brief-Keyword association created with ID: {brief_keyword['id']}")

            # Create SERP query
            query_data = {
                "query": "best seo practices",
                "brief_id": brief["id"]
            }
            query = await create_serp_query(client, auth_data, query_data)
            logger.info(f"✅ SERP query created with ID: {query['id']}")

    except Exception as e:
        logger.error(f"Error in happy path test: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main()) 