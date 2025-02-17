#!/usr/bin/env python3
"""Test script to verify that our backend implementation matches frontend expectations.

This script tests the endpoints described in backend_api_todo.md to ensure
that our backend provides exactly what the frontend expects.
"""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC
from typing import Optional, List, Dict, Any
import json
import pytest
from httpx import AsyncClient
from src.app.main import app

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

import httpx
from httpx import AsyncClient
from sqlalchemy import select, delete, func, text
from arq.connections import RedisSettings, create_pool

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, TrackedPage, BriefSection, SnapshotHeading, BriefKeyword, Keyword, PageSnapshot, Placement
from src.app.models.project import Project
from src.app.models.tenant import Tenant

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"

# Test Data
TEST_TENANT = {
    "name": "Frontend Test AG",
    "description": "Test company for frontend integration",
    "domain": "frontendtest.com"
}

TEST_PROJECT = {
    "name": "Frontend Integration Project",
    "description": "Testing frontend integration endpoints",
}

TEST_DOCUMENT = {
    "title": "Test Document",
    "description": "Test document for frontend integration",
    "status": "draft",
    "priority": 1,
    "focus_keyword": "test keyword",
    "country": "de",
    "language": "de",
    "url": "https://frontendtest.com/test-page",
    "brief_metadata": {
        "test_key": "test_value"
    }
}

TEST_HEADING = {
    "text": "Test Heading",
    "position": 1,
    "level": 1
}

TEST_KEYWORD = {
    "text": "test keyword",
    "search_volume": 1000,
    "difficulty": 50,
    "keyword_text": "test keyword",
    "language": "DE",
    "volume": 1000,
    "kd": 50,
    "score": 0.8,
    "suggested": False,
    "ai_suggested": False,
    "competitor_usage": {
        "top_10_count": 5,
        "avg_position": 3.5
    }
}

async def cleanup_test_data():
    """Clean up any existing test data."""
    logger.info("Cleaning up existing test data...")
    async with async_session() as session:
        # Delete all test data in correct order
        # First delete placements as they reference headings and brief_keywords
        await session.execute(delete(Placement))
        
        # Delete headings and snapshots
        await session.execute(delete(SnapshotHeading))
        await session.execute(delete(PageSnapshot))
        
        # Delete brief_keywords before briefs
        await session.execute(delete(BriefKeyword))
        
        # Delete keywords
        await session.execute(delete(Keyword))
        
        # Delete brief sections and tracked pages
        await session.execute(delete(BriefSection))
        await session.execute(delete(TrackedPage))
        
        # Now we can safely delete briefs
        await session.execute(delete(Brief))
        
        # Finally delete projects and tenants
        await session.execute(delete(Project))
        await session.execute(delete(Tenant))
        
        await session.commit()
        
        logger.info("Cleanup complete")

async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    # Step 1: Login with credentials
    login_data = {
        "email": settings.ADMIN_EMAIL,  # admin@example.com from .env
        "password": settings.ADMIN_PASSWORD  # admin123 from .env
    }
    
    try:
        response = await client.post(
            "/login/",  # Use the JSON endpoint
            json=login_data  # Send as JSON
        )
        
        if response.status_code != 200:
            logger.error(f"Login failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()
            
        token_data = response.json()
        logger.info("✅ Login successful!")
        logger.info(f"User details: {json.dumps(token_data['user'], indent=2)}")
        
        # Save access token and refresh token cookie
        access_token = token_data["access_token"]
        refresh_token = response.cookies.get("refresh_token")
        
        if not refresh_token:
            logger.error("No refresh token found in login response cookies")
            logger.error(f"Available cookies: {response.cookies}")
            raise ValueError("No refresh token found in login response cookies")
            
        return token_data
        
    except Exception as e:
        logger.error(f"Login failed: {str(e)}")
        raise

async def setup_test_environment(client: AsyncClient, token: dict) -> dict:
    """Set up test tenant and project."""
    # Create tenant
    response = await client.post(
        f"{BASE_URL}/seo/tenants",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=TEST_TENANT
    )
    response.raise_for_status()
    tenant = response.json()
    logger.info(f"Created tenant: {tenant['name']} (ID: {tenant['id']})")

    # Create project
    TEST_PROJECT["tenant_id"] = tenant["id"]
    response = await client.post(
        f"{BASE_URL}/seo/projects",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json=TEST_PROJECT
    )
    response.raise_for_status()
    project = response.json()
    logger.info(f"Created project: {project['name']} (ID: {project['id']})")

    return {"tenant": tenant, "project": project}

pytestmark = pytest.mark.asyncio

@pytest.fixture
async def client():
    """Create a test client."""
    async with AsyncClient(app=app, base_url="http://localhost:8000") as client:
        yield client

@pytest.fixture
async def token(client: AsyncClient) -> str:
    """Get auth token."""
    response = await login(client)
    return response["access_token"]

@pytest.fixture
async def project_id(client: AsyncClient, token: str) -> int:
    """Set up test environment and return project ID."""
    env_data = await setup_test_environment(client, token)
    return env_data["project"]["id"]

@pytest.mark.asyncio
async def test_document_crud(client: AsyncClient, token: str, project_id: int):
    """Test document CRUD operations according to frontend expectations."""
    logger.info("\nTesting Document CRUD Operations...")
    
    # Get tenant ID from project
    response = await client.get(
        f"{BASE_URL}/seo/projects/{project_id}",
        headers={"Authorization": f"Bearer {token}"}
    )
    response.raise_for_status()
    project = response.json()
    tenant_id = project["tenant_id"]
    
    # Create document
    doc_data = {
        "project_id": project_id,
        "title": TEST_DOCUMENT["title"],
        "description": TEST_DOCUMENT["description"],
        "status": TEST_DOCUMENT["status"],
        "priority": TEST_DOCUMENT["priority"],
        "focus_keyword": TEST_DOCUMENT["focus_keyword"],
        "country": TEST_DOCUMENT["country"],
        "language": TEST_DOCUMENT["language"],
        "url": TEST_DOCUMENT["url"],
        "brief_metadata": TEST_DOCUMENT["brief_metadata"]
    }
    
    logger.info(f"Creating document with data: {doc_data}")
    response = await client.post(
        f"{BASE_URL}/seo/briefs",  # Use consistent URL pattern with BASE_URL
        headers={"Authorization": f"Bearer {token}"},
        json=doc_data
    )
    
    if response.status_code != 201:  # Expect 201 Created status
        logger.error(f"Document creation failed with status {response.status_code}")
        logger.error(f"Response: {response.text}")
        response.raise_for_status()
        
    doc = response.json()
    doc_id = doc["id"]
    logger.info(f"Created document: {doc['title']} (ID: {doc_id})")
    
    # Verify document structure matches frontend expectations
    assert "url" in doc, "Document response must include 'url'"
    assert "focus_keyword" in doc, "Document response must include 'focus_keyword'"
    assert "title" in doc, "Document response must include 'title'"
    assert "country" in doc, "Document response must include 'country'"
    assert "language" in doc, "Document response must include 'language'"
    assert "status" in doc, "Document response must include 'status'"
    assert "priority" in doc, "Document response must include 'priority'"
    assert "brief_metadata" in doc, "Document response must include 'brief_metadata'"
    
    # Verify values
    assert doc["focus_keyword"] == TEST_DOCUMENT["focus_keyword"], "focus_keyword mismatch"
    assert doc["country"] == TEST_DOCUMENT["country"], "country mismatch"
    assert doc["language"] == TEST_DOCUMENT["language"], "language mismatch"
    assert doc["status"] == TEST_DOCUMENT["status"], "status mismatch"
    assert doc["priority"] == TEST_DOCUMENT["priority"], "priority mismatch"
    
    # Get document list
    response = await client.get(
        f"{BASE_URL}/seo/briefs",
        headers={"Authorization": f"Bearer {token}"}
    )
    response.raise_for_status()
    docs = response.json()
    assert isinstance(docs, list), "Documents endpoint should return a list"
    assert len(docs) > 0, "Documents list should not be empty"
    
    # Get single document
    response = await client.get(
        f"{BASE_URL}/seo/briefs/{doc_id}",
        headers={"Authorization": f"Bearer {token}"}
    )
    response.raise_for_status()
    doc_detail = response.json()
    
    # Test document sections
    sections = [
        "overview",
        "performance",
        "keyword_analysis",
        "competitor_analysis",
        "seo_structure",
        "content_analysis"
    ]
    
    for section in sections:
        logger.info(f"\nTesting {section} section...")
        
        # Get section data
        response = await client.get(
            f"{BASE_URL}/seo/briefs/{doc_id}/{section}",
            headers={"Authorization": f"Bearer {token}"}
        )
        response.raise_for_status()
        section_data = response.json()
        
        # Verify section structure
        assert "section_text" in section_data, f"{section} must include 'section_text'"
        assert "display" in section_data, f"{section} must include 'display' flag"
        
        # Test section text update
        new_text = f"Updated {section} text"
        response = await client.put(
            f"{BASE_URL}/seo/briefs/{doc_id}/section_text",
            headers={"Authorization": f"Bearer {token}"},
            json={"text": new_text, "section": section}
        )
        response.raise_for_status()
        
        # Test section display toggle
        response = await client.put(
            f"{BASE_URL}/seo/briefs/{doc_id}/section_display",
            headers={"Authorization": f"Bearer {token}"},
            json={"status": False, "section": section}
        )
        response.raise_for_status()
    
    # Set up test data for keyword placement
    logger.info("\nSetting up test data for keyword placement...")

    # Create tracked page
    tracked_page_data = {
        "main_url": TEST_DOCUMENT["url"],
        "language": TEST_DOCUMENT["language"].upper(),  # Convert to uppercase for enum
        "status": "ACTIVE",  # Use correct enum value
        "page_type": "LANDING",  # Use correct enum value
        "brief_id": doc_id,
        "tenant_id": tenant_id,  # Add tenant ID from project
        "kpi_data": {}
    }
    logger.info(f"Creating tracked page with data: {tracked_page_data}")
    try:
        response = await client.post(
            f"{BASE_URL}/seo/tracked-pages",
            headers={"Authorization": f"Bearer {token}"},
            json=tracked_page_data
        )
        response.raise_for_status()
    except httpx.HTTPStatusError as e:
        logger.error(f"Failed to create tracked page. Status: {e.response.status_code}")
        logger.error(f"Response: {e.response.text}")
        raise
    tracked_page = response.json()

    # Create keyword
    keyword_data = {
        "keyword_text": TEST_KEYWORD["keyword_text"],
        "language": TEST_KEYWORD["language"],
        "volume": TEST_KEYWORD["volume"],
        "kd": TEST_KEYWORD["kd"],
        "score": TEST_KEYWORD["score"],
        "suggested": TEST_KEYWORD["suggested"],
        "ai_suggested": TEST_KEYWORD["ai_suggested"],
        "competitor_usage": TEST_KEYWORD["competitor_usage"]
    }
    response = await client.post(
        f"{BASE_URL}/seo/keywords",
        headers={"Authorization": f"Bearer {token}"},
        json=keyword_data
    )
    response.raise_for_status()
    keyword = response.json()

    # Create brief keyword
    brief_keyword_data = {
        "brief_id": doc_id,
        "keyword_id": keyword["id"],
        "importance": 1
    }
    response = await client.post(
        f"{BASE_URL}/seo/brief-keywords",
        headers={"Authorization": f"Bearer {token}"},
        json=brief_keyword_data
    )
    response.raise_for_status()
    brief_keyword = response.json()

    # Create heading
    async with async_session() as session:
        # First create a PageSnapshot
        now = datetime.now(UTC)  # Create timezone-aware datetime
        snapshot = PageSnapshot(
            tracked_page_id=tracked_page["id"],
            url=TEST_DOCUMENT["url"],
            title=TEST_DOCUMENT["title"],
            content="Test content",
            content_hash="test_hash",
            page_metadata={},
            scraped_at=now  # Use timezone-aware datetime
        )
        session.add(snapshot)
        await session.flush()  # Get the snapshot ID

        # Now create the heading with snapshot_id
        heading = SnapshotHeading(
            snapshot_id=snapshot.id,
            text=TEST_HEADING["text"],
            position=TEST_HEADING["position"],
            level=TEST_HEADING["level"]
        )
        session.add(heading)
        await session.commit()
        await session.refresh(heading)

    # Test keyword placement
    logger.info("\nTesting keyword placement...")
    placement_data = {
        "heading_id": heading.id,
        "keyword_data_id": brief_keyword["id"],
        "manual": True
    }
    response = await client.post(
        f"{BASE_URL}/seo/briefs/{doc_id}/keyword_placements",
        headers={"Authorization": f"Bearer {token}"},
        json=placement_data
    )
    response.raise_for_status()
    placement = response.json()

    # Verify placement
    assert placement["heading_id"] == heading.id
    assert placement["keyword_data_id"] == brief_keyword["id"]
    assert placement["manual"] == True
    assert "position" in placement
    assert "date" in placement

    # Test delete placement
    response = await client.delete(
        f"{BASE_URL}/seo/briefs/keyword_placements/{placement['placement_id']}",
        headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 204
    
    # Test document deletion
    response = await client.delete(
        f"{BASE_URL}/seo/briefs/{doc_id}",
        headers={"Authorization": f"Bearer {token}"}
    )
    response.raise_for_status()
    
    logger.info("\n✅ Document CRUD tests completed successfully!")

async def main():
    """Run the test script."""
    try:
        # Clean up any existing test data
        await cleanup_test_data()
        
        # Create httpx client with follow_redirects=True
        async with AsyncClient(base_url=BASE_URL, follow_redirects=True) as client:
            try:
                # Login
                logger.info("Logging in...")
                auth_data = await login(client)
                
                # Set up test environment
                env_data = await setup_test_environment(client, auth_data)
                
                # Test document CRUD
                await test_document_crud(
                    client=client,
                    token=auth_data["access_token"],
                    project_id=env_data["project"]["id"]
                )
                
            except Exception as e:
                logger.error(f"❌ Test failed: {str(e)}")
                raise
            finally:
                # Clean up test data
                await cleanup_test_data()
    except Exception as e:
        logger.error(f"Error during test: {str(e)}")
        raise

if __name__ == "__main__":
    asyncio.run(main()) 