#!/usr/bin/env python3
import sys
import os
import logging
import asyncio
import json
from pathlib import Path
from datetime import datetime, UTC
from typing import Optional, Dict, Any
import httpx

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.models.enums import LanguageEnum, CountryEnum
from httpx import AsyncClient
from sqlalchemy import select

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/test_brief_status.log')
    ]
)
logger = logging.getLogger(__name__)

# Add API base URL and credentials constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

async def create_test_brief() -> int:
    """Create a test brief if none exists."""
    async with async_session() as session:
        # Get first tenant
        tenant_result = await session.execute(select(Tenant).limit(1))
        tenant = tenant_result.scalar_one_or_none()
        if not tenant:
            logger.error("No tenants found in database")
            return None

        # Get first superuser
        user_result = await session.execute(
            select(User).where(User.is_superuser == True).limit(1)
        )
        user = user_result.scalar_one_or_none()
        if not user:
            logger.error("No superuser found in database")
            return None

        # Create test brief
        test_brief = Brief(
            title="Allianz KFZ-Versicherung Analysis",
            description="Competitive analysis of Allianz car insurance landing page",
            focus_keyword="kfz versicherung",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            tenant_id=tenant.id,
            created_by_id=user.id,
            status="not_started",
            brief_metadata={
                "target_url": "https://www.allianz.de/auto/kfz-versicherung/",
                "target_keywords": [
                    "kfz versicherung",
                    "autoversicherung",
                    "kfz versicherung vergleich",
                    "kfz versicherung kosten",
                    "allianz kfz versicherung"
                ]
            }
        )
        session.add(test_brief)
        await session.commit()
        await session.refresh(test_brief)
        logger.info(f"Created test brief with ID: {test_brief.id}")
        return test_brief.id

async def get_auth_token() -> str:
    """Get auth token for API requests."""
    async with AsyncClient(base_url=BASE_URL) as client:
        # Step 1: Login with credentials
        login_data = {
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD
        }
        
        try:
            response = await client.post(
                "/login/",
                json=login_data
            )
            
            if response.status_code != 200:
                logger.error(f"Login failed with status {response.status_code}")
                logger.error(f"Response: {response.text}")
                response.raise_for_status()
                
            token_data = response.json()
            logger.info("✅ Login successful!")
            return token_data["access_token"]
            
        except Exception as e:
            logger.error(f"Login failed: {str(e)}")
            raise

async def get_brief_status(client: AsyncClient, brief_id: int, token: str) -> Dict[str, Any]:
    """Get brief processing status from API."""
    response = await client.get(
        f"/seo/briefs/{brief_id}/processing-status",
        headers={"Authorization": f"Bearer {token}"}
    )
    response.raise_for_status()
    return response.json()

async def monitor_brief_status(client: AsyncClient, brief_id: int, token: str) -> None:
    """Monitor brief status until completion."""
    try:
        while True:
            status_data = await get_brief_status(client, brief_id, token)
            
            # Pretty print the status
            logger.info("\nBrief Status Update:")
            logger.info(f"Status: {status_data.get('status')}")
            logger.info(f"Message: {status_data.get('message')}")
            
            if status_data.get('details'):
                logger.info("Details:")
                for key, value in status_data['details'].items():
                    logger.info(f"  {key}: {value}")
            
            if status_data.get('history'):
                logger.info("\nRecent History:")
                for entry in status_data['history']:
                    logger.info(f"  {entry['timestamp']}: [{entry['step']}] {entry['message']}")
            
            # Stop if processing is complete or failed
            if status_data.get('status') in ('completed', 'failed', 'not_started'):
                break
            
            await asyncio.sleep(1)  # Poll every second
            
    except Exception as e:
        logger.error(f"Error monitoring brief status: {str(e)}")

async def reset_failed_brief(brief_id: int) -> None:
    """Reset a failed brief back to not_started state."""
    async with async_session() as session:
        result = await session.execute(
            select(Brief).where(Brief.id == brief_id)
        )
        brief = result.scalar_one_or_none()
        if brief and brief.status == "failed":
            brief.status = "not_started"
            brief.started_at = None
            brief.completed_at = None
            brief.brief_metadata = {}  # Initialize with empty dict instead of None
            await session.commit()
            logger.info(f"Reset brief {brief_id} status to not_started")

async def run_test(brief_id: int) -> None:
    """Run the test scenario."""
    try:
        # Get auth token
        token = await get_auth_token()
        
        # Create HTTP client with base URL and increased timeouts
        timeout = httpx.Timeout(30.0)  # 30 seconds for all operations
        async with AsyncClient(base_url=BASE_URL, timeout=timeout) as client:
            # First check current status
            logger.info(f"\nChecking initial status for brief {brief_id}")
            initial_status = await get_brief_status(client, brief_id, token)
            logger.info(f"Initial status: {json.dumps(initial_status, indent=2)}")
            
            # If brief is being processed, monitor its status
            if initial_status.get('status') in ('processing', 'in_progress'):
                logger.info("\nBrief is being processed, monitoring status...")
                await monitor_brief_status(client, brief_id, token)
            else:
                logger.info(f"\nBrief is not being processed (status: {initial_status.get('status')})")
                
                # If failed, reset it
                if initial_status.get('status') == 'failed':
                    logger.info("\nResetting failed brief...")
                    await reset_failed_brief(brief_id)
                    initial_status['status'] = 'not_started'
                
                # Trigger processing if not started
                if initial_status.get('status') == 'not_started':
                    logger.info("\nTriggering brief processing...")
                    response = await client.post(
                        f"/seo/briefs/{brief_id}/process",
                        headers={"Authorization": f"Bearer {token}"}
                    )
                    response.raise_for_status()
                    
                    logger.info("\nMonitoring processing status...")
                    await monitor_brief_status(client, brief_id, token)
    
    except Exception as e:
        logger.error(f"Test failed: {str(e)}")

async def get_latest_brief() -> Optional[int]:
    """Get the ID of the latest brief for testing."""
    async with async_session() as session:
        result = await session.execute(select(Brief).order_by(Brief.id.desc()).limit(1))
        brief = result.scalar_one_or_none()
        return brief.id if brief else None

async def main():
    """Main test function."""
    try:
        # Always create a new test brief
        logger.info("Creating a new test brief...")
        brief_id = await create_test_brief()
        if not brief_id:
            logger.error("Failed to create test brief")
            return
        
        logger.info(f"Testing status endpoint with brief {brief_id}")
        await run_test(brief_id)
        
    except Exception as e:
        logger.error(f"Test script failed: {str(e)}")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...") 