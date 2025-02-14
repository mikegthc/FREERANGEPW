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
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import Brief, BriefKeyword
from src.app.models.keyword import Keyword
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
        "main_url": "https://example.com/product1",
        "language": "EN",
        "page_type": "PRODUCT",
        "status": "ACTIVE",
        "title": "Product 1",
        "description": "This is product 1",
        "kpi_data": {
            "traffic": 1000,
            "conversion_rate": 2.5
        }
    },
    {
        "main_url": "https://example.com/product2",
        "language": "FR",
        "page_type": "PRODUCT",
        "status": "ACTIVE",
        "title": "Product 2",
        "description": "This is product 2",
        "kpi_data": {
            "traffic": 2000,
            "conversion_rate": 3.0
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
        "focus_keyword": "car insurance quotes online",  # Using the first keyword text
        "country": "US",  # Country code for SERPAPI search
        "language": "en"  # Language for SERPAPI search and keyword generation
    }
]

TEST_KEYWORDS = [
    {
        "keyword_text": "car insurance quotes online",
        "language": "EN",
        "volume": 110000,
        "kd": 67,
        "competitor_usage": {
            "top_10_count": 8,
            "avg_position": 2.5
        }
    },
    {
        "keyword_text": "cheap car insurance",
        "language": "EN",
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
    """Clean all tables in the database."""
    logger.info("Cleaning database tables...")
    
    try:
        # Import models to ensure they are registered with SQLAlchemy
        from src.app.models import (
            User,
            Tenant,
            Project,
            TrackedPage,
            Brief,
            BriefSection,
            Keyword,
            BriefKeyword,
            PageSnapshot,
            PerformanceMetrics,
            SerpQuery,
            SerpEntry,
            SnapshotHeading,
            Placement,
        )
        from src.app.models.tenant_user import TenantUser
        
        session = local_session()
        try:
            # Delete data from tables in reverse order of dependencies
            tables_to_clean = [
                "serp_entry",
                "serp_query",
                "performance_metrics",
                "placement",
                "snapshot_heading",
                "page_snapshot",
                "brief_keyword",
                "keyword",
                "brief_section",
                "tracked_pages",
                "brief",
                "projects",
                "tenant_users",
                "tenants",
                "users"
            ]
            
            for table in tables_to_clean:
                try:
                    session.execute(text(f"TRUNCATE TABLE {table} CASCADE"))
                    logger.info(f"✅ Cleaned table: {table}")
                except Exception as e:
                    logger.warning(f"⚠️ Could not clean table {table}: {str(e)}")
                    continue
            
            session.commit()
        finally:
            session.close()
            
        # Create superuser using async script
        subprocess.run(["poetry", "run", "python", "src/scripts/create_first_superuser.py"], check=True)
        logger.info("✅ Database cleaned successfully")
    except Exception as e:
        logger.error(f"Error cleaning database: {e}")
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
    """Login as admin user."""
    response = await client.post(
        f"{BASE_URL}/login/",  # Use the JSON-based login endpoint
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

def prepare_page_data(page_data: dict) -> dict:
    """Convert enum values to strings for API requests."""
    data = page_data.copy()
    if isinstance(data.get('language'), LanguageEnum):
        data['language'] = data['language'].value
    if isinstance(data.get('page_type'), PageType):
        data['page_type'] = data['page_type'].value
    if isinstance(data.get('status'), PageStatus):
        data['status'] = data['status'].value
    return data

async def create_tracked_page(client: AsyncClient, token: dict, page_data: dict) -> dict:
    """Create a new tracked page."""
    prepared_data = prepare_page_data(page_data)
    response = await client.post(
        f"{BASE_URL}/seo/tracked-pages/",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=prepared_data,
    )
    try:
        response.raise_for_status()
    except Exception as e:
        logger.error(f"Error creating tracked page, response: {response.text}")
        raise e
    page = response.json()
    
    # Verify page was created
    if not await verify_entity(client, token, "seo/tracked-pages", page["id"]):
        raise RuntimeError(f"Failed to verify tracked page {page['id']}")
    
    return page

async def create_brief(client: AsyncClient, token: dict, brief_data: dict) -> dict:
    """Create a new SEO brief."""
    response = await client.post(
        f"{BASE_URL}/seo/briefs",
        headers={
            "Authorization": f"Bearer {token['access_token']}",
            "Content-Type": "application/json"
        },
        json=brief_data,
    )
    response.raise_for_status()
    brief = response.json()

    # Verify brief was created
    if not await verify_entity(client, token, "seo/briefs", brief["id"]):
        raise RuntimeError(f"Failed to verify brief {brief['id']}")

    return brief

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
        f"{BASE_URL}/seo/brief-keywords",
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
        f"{BASE_URL}/seo/serp_queries",
        headers={"Authorization": f"Bearer {auth_data['access_token']}"},
        json=query_data,
    )
    response.raise_for_status()
    return response.json()

async def trigger_serp_search(client: AsyncClient, token: dict, brief_id: int) -> dict:
    """Trigger a SERP search for a brief."""
    response = await client.post(
        f"{BASE_URL}/seo/serp/",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json={"brief_id": brief_id}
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

            # Create keywords
            logger.info("Creating keywords...")
            keywords = []
            for keyword_data in TEST_KEYWORDS:
                keyword = await create_keyword(client, auth_data, keyword_data)
                keywords.append(keyword)
                logger.info(f"✅ Keyword created with ID: {keyword['id']}")

            # Update brief test data with project_id
            brief_data = TEST_BRIEFS[0]
            brief_data["project_id"] = projects[0]["id"]

            # Create brief
            logger.info("Creating brief...")
            brief = await create_brief(client, auth_data, brief_data)
            logger.info(f"✅ Brief created with ID: {brief['id']}")

            # Associate first tracked page with brief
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
                "brief_id": brief["id"],
                "location": "US",
                "language": "en",
                "device": "desktop"
            }
            query = await create_serp_query(client, auth_data, query_data)
            logger.info(f"✅ SERP query created with ID: {query['id']}")

            # Trigger SERP search
            logger.info("Triggering SERP search...")
            serp_result = await trigger_serp_search(client, auth_data, brief["id"])
            logger.info(f"✅ SERP search queued with job ID: {serp_result['job_id']}")

    except Exception as e:
        logger.error(f"Error in happy path test: {str(e)}")
        raise e

if __name__ == "__main__":
    asyncio.run(main())
