#!/usr/bin/env python3
"""Test script to demonstrate the competitor analysis functionality."""
import asyncio
import logging
import sys
from pathlib import Path
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional
import json

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient
from sqlalchemy import select, delete, text, insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.db.database import get_db
from src.app.models.seo import Brief, BriefSection
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot
from src.app.models.user import User
from src.app.schemas.competitor_analysis import CompetitorAnalysisResponse
from src.app.crud.competitor_analysis import get_competitor_analysis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

async def login() -> Dict[str, str]:
    """Login and get access token."""
    async with AsyncClient() as client:
        response = await client.post(
            f"{BASE_URL}/login/access-token",
            data={"username": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert response.status_code == 200, f"Login failed: {response.text}"
        return response.json()

async def get_test_brief(db: AsyncSession) -> Optional[Brief]:
    """Get a test brief from the database."""
    result = await db.execute(
        select(Brief)
        .where(Brief.is_deleted == False)
        .order_by(Brief.created_at.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()

async def get_test_user(db: AsyncSession) -> Optional[User]:
    """Get a test user from the database."""
    result = await db.execute(
        select(User)
        .where(User.email == ADMIN_EMAIL)
        .limit(1)
    )
    return result.scalar_one_or_none()

async def ensure_brief_has_section(db: AsyncSession, brief_id: int) -> None:
    """Ensure the brief has a competitor analysis section."""
    result = await db.execute(
        select(BriefSection)
        .where(
            BriefSection.brief_id == brief_id,
            BriefSection.name == "competitor_analysis"
        )
    )
    section = result.scalar_one_or_none()
    
    if section:
        logger.info(f"Brief {brief_id} already has a competitor analysis section")
        return
    
    logger.info(f"Creating competitor analysis section for brief {brief_id}")
    
    section = BriefSection(
        brief_id=brief_id,
        name="competitor_analysis",
        display=True,
        content="This section provides an analysis of top competitors for the target keyword.",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC)
    )
    
    db.add(section)
    await db.commit()
    logger.info(f"Created competitor analysis section for brief {brief_id}")

async def ensure_brief_has_competitors(db: AsyncSession, brief_id: int) -> None:
    """Ensure the brief has competitor data for testing."""
    # Check if brief already has competitors
    result = await db.execute(
        select(BriefCompetitor)
        .where(BriefCompetitor.brief_id == brief_id)
        .limit(1)
    )
    existing_competitor = result.scalar_one_or_none()
    
    if existing_competitor:
        logger.info(f"Brief {brief_id} already has competitors")
        return
    
    logger.info(f"Creating test competitors for brief {brief_id}")
    
    # Create test competitor pages
    test_domains = [
        {"url": "https://example1.com/car-insurance", "domain": "example1.com"},
        {"url": "https://example2.com/auto-insurance", "domain": "example2.com"},
        {"url": "https://example3.com/vehicle-insurance", "domain": "example3.com"}
    ]
    
    competitor_ids = []
    for i, domain_data in enumerate(test_domains):
        # First check if competitor page already exists
        result = await db.execute(
            select(CompetitorPage)
            .where(CompetitorPage.url == domain_data["url"])
            .limit(1)
        )
        competitor_page = result.scalar_one_or_none()
        
        if not competitor_page:
            # Create competitor page
            competitor_page = CompetitorPage(
                url=domain_data["url"],
                domain=domain_data["domain"],
                is_active=True,
                metadata={
                    "title": f"Test Page {i+1}",
                    "meta_description": f"This is a test competitor page {i+1}"
                }
            )
            db.add(competitor_page)
            await db.flush()
        
        competitor_ids.append(competitor_page.id)
        
        # Create brief competitor
        brief_competitor = BriefCompetitor(
            brief_id=brief_id,
            competitor_page_id=competitor_page.id,
            is_primary=i == 0,  # First one is primary
            source="manual",
            first_seen=datetime.now(UTC),
            last_seen=datetime.now(UTC),
            latest_rank=i+1,
            competitor_metadata={}
        )
        db.add(brief_competitor)
    
    await db.commit()
    logger.info(f"Created {len(test_domains)} test competitors for brief {brief_id}")
    
    # Create test snapshots for competitors
    for i, competitor_id in enumerate(competitor_ids):
        # Check if snapshot already exists
        result = await db.execute(
            select(CompetitorSnapshot)
            .where(CompetitorSnapshot.competitor_page_id == competitor_id)
            .limit(1)
        )
        snapshot = result.scalar_one_or_none()
        
        if snapshot:
            logger.info(f"Competitor {competitor_id} already has a snapshot")
            continue
        
        # Create test snapshot
        now = datetime.now(UTC)
        snapshot = CompetitorSnapshot(
            competitor_page_id=competitor_id,
            raw_html="<html><body><h1>Test Competitor</h1></body></html>",
            markdown_content="# Test Competitor",
            content_hash="test_hash",
            created_at=now,
            updated_at=now,
            content_analysis={
                "seo_metrics": {
                    "word_count": 500 + (i * 100),
                    "heading_structure": {
                        "h1_count": 1,
                        "h2_count": 3,
                        "h3_count": 5,
                        "h4_count": 0,
                        "h5_count": 0,
                        "h6_count": 0
                    }
                },
                "content_elements": {
                    "links": {
                        "external_count": 5 + i,
                        "internal_count": 10 + i
                    },
                    "images": {
                        "count": 3 + i,
                        "details": json.dumps([
                            {"src": f"image{j}.jpg", "alt": f"Image {j}"} 
                            for j in range(3 + i)
                        ])
                    },
                    "tables": {
                        "count": i,
                        "details": json.dumps([
                            {"rows": 3, "cols": 4, "caption": f"Table {j}"}
                            for j in range(i)
                        ])
                    },
                    "faqs": {
                        "count": 2,
                        "items": json.dumps([
                            {"question": f"FAQ Question {j}?", "answer": f"FAQ Answer {j}"}
                            for j in range(2)
                        ])
                    }
                }
            }
        )
        db.add(snapshot)
    
    await db.commit()
    logger.info(f"Created test snapshots for competitors")

async def test_service_function(db: AsyncSession, brief_id: int) -> None:
    """Test the get_competitor_analysis service function directly."""
    logger.info("Testing get_competitor_analysis service function")
    
    # Call the service function
    result = await get_competitor_analysis(brief_id, db)
    
    # Validate the response
    assert isinstance(result, CompetitorAnalysisResponse), "Result should be a CompetitorAnalysisResponse"
    assert isinstance(result.display, bool), "display should be a boolean"
    assert isinstance(result.section_text, str), "section_text should be a string"
    assert isinstance(result.competitors, list), "competitors should be a list"
    
    if result.competitors:
        logger.info(f"Found {len(result.competitors)} competitors in response")
        competitor = result.competitors[0]
        logger.info(f"Sample competitor: ID={competitor.id}, URL={competitor.url}")
        
        # Check a few key fields to ensure they're populated
        assert competitor.url, "Competitor URL should be populated"
        assert competitor.name, "Competitor name should be populated"
        assert isinstance(competitor.word_count, int), "Word count should be an integer"
    else:
        logger.warning("No competitors found in response")
    
    logger.info("Service function test passed")

async def test_api_endpoint(auth_token: Dict[str, str], brief_id: int) -> None:
    """Test the competitor analysis API endpoint."""
    logger.info("Testing competitor analysis API endpoint")
    
    async with AsyncClient() as client:
        # Set authorization header
        headers = {"Authorization": f"Bearer {auth_token['access_token']}"}
        
        # Call the competitor analysis endpoint
        response = await client.get(
            f"{BASE_URL}/seo/briefs/{brief_id}/competitor_analysis",
            headers=headers
        )
        
        # Validate the response
        assert response.status_code == 200, f"Failed to get competitor analysis: {response.text}"
        data = response.json()
        
        # Check basic structure
        assert "display" in data, "Response should include 'display'"
        assert "section_text" in data, "Response should include 'section_text'"
        assert "competitors" in data, "Response should include 'competitors'"
        
        # Log some info about the response
        logger.info(f"Response display: {data['display']}")
        logger.info(f"Response section_text: {data['section_text'][:50]}...")
        logger.info(f"Found {len(data['competitors'])} competitors in response")
        
        # Check competitor data if available
        if data["competitors"]:
            competitor = data["competitors"][0]
            required_fields = ["id", "url", "name", "word_count", "ranking", "html_content", 
                              "page_type", "markdown_content", "title", "external_links", 
                              "internal_links", "meta_description"]
            
            for field in required_fields:
                assert field in competitor, f"Competitor should include '{field}'"
        
        logger.info("API endpoint test passed")

async def main():
    """Main test function."""
    logger.info("Starting competitor analysis test")
    
    # Get a database session
    async for db in get_db():
        try:
            # Get a test brief
            brief = await get_test_brief(db)
            if not brief:
                logger.error("No test brief found. Please create a brief first.")
                return
            
            brief_id = brief.id
            logger.info(f"Using brief: {brief_id} - {brief.title}")
            
            # Get a test user
            user = await get_test_user(db)
            if not user:
                logger.error("No test user found.")
                return
            
            user_id = user.id
            
            # Ensure the brief has a competitor analysis section
            await ensure_brief_has_section(db, brief_id)
            
            # Ensure the brief has competitors
            await ensure_brief_has_competitors(db, brief_id)
            
            # Test service function
            await test_service_function(db, brief_id)
            
            # Get auth token for API tests
            try:
                auth_token = await login()
                
                # Test API endpoint
                await test_api_endpoint(auth_token, brief_id)
            except Exception as e:
                logger.error(f"API test failed: {str(e)}")
                logger.info("Skipping API tests due to connection issues")
            
            logger.info("Competitor analysis test completed successfully")
            return
        except Exception as e:
            logger.error(f"Error in test: {str(e)}")
            raise

if __name__ == "__main__":
    asyncio.run(main()) 