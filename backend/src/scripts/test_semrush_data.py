#!/usr/bin/env python3
"""
Test script for running the SEMrush data fetching process for keywords.

This script:
1. Logs in to the API
2. Calls the process-section API endpoint specifically for semrush_data
3. Verifies that keyword volume and KD data is properly saved to both Keyword and BriefKeyword tables

Usage:
    poetry run python src/scripts/test_semrush_data.py --brief-id <brief_id> [--force] [--verify]
"""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC, timedelta
from typing import Dict, Any, List, Optional
import json
import argparse
import httpx
import uuid
import time
from tabulate import tabulate

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings
from sqlalchemy import select
from src.app.models.seo import Keyword, BriefKeyword, Brief
from src.app.core.db.database import async_session

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD
WAIT_TIMEOUT = 600  # 10 minutes for extended SEMrush processing time

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_semrush_data.log')
    ]
)
logger = logging.getLogger(__name__)

async def login(client: httpx.AsyncClient) -> dict:
    """Login as admin user and get the authentication token."""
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
        
        return token_data
        
    except Exception as e:
        logger.error(f"Login failed: {str(e)}")
        raise

async def process_semrush_data_api(client: httpx.AsyncClient, token: dict, brief_id: int, force: bool = False, timeout: int = WAIT_TIMEOUT) -> Dict[str, Any]:
    """Call the process-section API endpoint to trigger semrush_data processing."""
    logger.info(f"Calling API to process semrush_data for brief {brief_id} with force={force}, timeout={timeout}s")
    
    try:
        # Call the process-section endpoint specifically for semrush_data
        process_url = f"/seo/briefs/{brief_id}/process-section/semrush_data"
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        
        # Add force parameter if needed - ensure it's passed as a query parameter
        params = {}
        if force:
            params["force"] = "true"  # FastAPI expects "true" as string for query params
        
        # Set client timeout for this request
        request_timeout = httpx.Timeout(timeout, connect=30.0, read=timeout, write=30.0)
        
        process_response = await client.post(
            process_url, 
            headers=headers, 
            params=params, 
            timeout=request_timeout
        )
        process_response.raise_for_status()
        result = process_response.json()
        
        logger.info(f"✅ API call successful: {result}")
        return result
            
    except httpx.HTTPError as e:
        error_msg = f"HTTP error calling API: {str(e)}"
        logger.error(error_msg)
        if hasattr(e, 'response') and e.response:
            logger.error(f"Response status: {e.response.status_code}")
            logger.error(f"Response text: {e.response.text}")
        raise
    except Exception as e:
        error_msg = f"Error calling API: {str(e)}"
        logger.error(error_msg)
        raise

async def get_task_status(client: httpx.AsyncClient, token: dict, task_id: str) -> Dict[str, Any]:
    """Get the status of a task."""
    logger.info(f"Getting status for task {task_id}")
    
    try:
        status_url = f"/tasks/{task_id}"
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        
        status_response = await client.get(status_url, headers=headers)
        status_response.raise_for_status()
        status = status_response.json()
        
        return status
    except Exception as e:
        logger.error(f"Error getting task status: {str(e)}")
        raise

async def wait_for_task_completion(client: httpx.AsyncClient, token: dict, task_id: str, timeout: int = WAIT_TIMEOUT) -> Dict[str, Any]:
    """Wait for a task to complete."""
    logger.info(f"Waiting for task {task_id} to complete (timeout: {timeout}s)")
    
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            status = await get_task_status(client, token, task_id)
            current_status = status.get("status")
            logger.info(f"Task status: {current_status}, Progress: {status.get('progress', 0)}%")
            
            if current_status in ["completed", "failed"]:
                logger.info(f"Task finished with status {current_status}")
                return status
            
            # Wait before checking again
            await asyncio.sleep(5)
        except Exception as e:
            logger.error(f"Error while waiting for task: {str(e)}")
            await asyncio.sleep(5)
    
    logger.error(f"Timeout waiting for task {task_id}")
    return {"status": "timeout"}

async def verify_keyword_data(brief_id: int) -> None:
    """Verify that keyword data has been properly saved."""
    logger.info(f"Verifying keyword data for brief {brief_id}")
    
    async with async_session() as session:
        # First, get the brief
        brief = await session.get(Brief, brief_id)
        if not brief:
            logger.error(f"Brief {brief_id} not found")
            return
        
        # Get all brief keywords
        stmt = select(BriefKeyword).where(
            BriefKeyword.brief_id == brief_id,
            BriefKeyword.is_deleted == False
        )
        result = await session.execute(stmt)
        brief_keywords = result.scalars().all()
        
        if not brief_keywords:
            logger.error(f"No keywords found for brief {brief_id}")
            return
        
        # Get the corresponding keywords
        keyword_ids = [bk.keyword_id for bk in brief_keywords]
        stmt = select(Keyword).where(
            Keyword.id.in_(keyword_ids),
            Keyword.is_deleted == False
        )
        result = await session.execute(stmt)
        keywords = {k.id: k for k in result.scalars().all()}
        
        # Build a table for display
        table_data = []
        missing_volume_count = 0
        missing_kd_count = 0
        total_keywords = len(brief_keywords)
        
        for bk in brief_keywords:
            keyword = keywords.get(bk.keyword_id)
            if not keyword:
                continue
                
            # Check for missing data
            if bk.volume is None:
                missing_volume_count += 1
            if bk.kd is None:
                missing_kd_count += 1
                
            # Add to table data
            table_data.append([
                keyword.keyword_text,
                bk.volume,
                bk.kd,
                keyword.volume,
                keyword.kd,
                "❌" if bk.volume is None else "✅",
                "❌" if bk.kd is None else "✅"
            ])
        
        # Sort by keywords with missing data first
        table_data.sort(key=lambda x: (x[5] == "✅", x[6] == "✅"))
        
        # Print summary
        logger.info(f"Total keywords: {total_keywords}")
        logger.info(f"Keywords missing volume in BriefKeyword table: {missing_volume_count} ({missing_volume_count/total_keywords*100:.1f}%)")
        logger.info(f"Keywords missing KD in BriefKeyword table: {missing_kd_count} ({missing_kd_count/total_keywords*100:.1f}%)")
        
        # Print table of results
        headers = ["Keyword", "BK.Volume", "BK.KD", "K.Volume", "K.KD", "Volume OK", "KD OK"]
        logger.info("\nKeyword Data:\n" + tabulate(table_data[:20], headers=headers, tablefmt="grid"))
        if len(table_data) > 20:
            logger.info(f"... and {len(table_data) - 20} more keywords")

async def fix_keyword_data(brief_id: int) -> None:
    """Fix keyword data by copying missing values from Keyword to BriefKeyword table."""
    logger.info(f"Fixing keyword data for brief {brief_id}")
    
    async with async_session() as session:
        async with session.begin():
            # Get all brief keywords
            stmt = select(BriefKeyword).where(
                BriefKeyword.brief_id == brief_id,
                BriefKeyword.is_deleted == False
            )
            result = await session.execute(stmt)
            brief_keywords = result.scalars().all()
            
            if not brief_keywords:
                logger.error(f"No keywords found for brief {brief_id}")
                return
            
            # Get the corresponding keywords
            keyword_ids = [bk.keyword_id for bk in brief_keywords]
            stmt = select(Keyword).where(
                Keyword.id.in_(keyword_ids),
                Keyword.is_deleted == False
            )
            result = await session.execute(stmt)
            keywords = {k.id: k for k in result.scalars().all()}
            
            # Update each brief keyword
            updated_count = 0
            for bk in brief_keywords:
                keyword = keywords.get(bk.keyword_id)
                if not keyword:
                    continue
                
                needs_update = False
                
                # Copy volume from Keyword if missing in BriefKeyword
                if bk.volume is None and keyword.volume is not None:
                    bk.volume = keyword.volume
                    needs_update = True
                
                # Copy KD from Keyword if missing in BriefKeyword
                if bk.kd is None and keyword.kd is not None:
                    bk.kd = keyword.kd
                    needs_update = True
                
                if needs_update:
                    bk.updated_at = datetime.now(UTC)
                    session.add(bk)
                    updated_count += 1
            
            logger.info(f"Updated {updated_count} brief keywords with missing data")

async def enqueue_direct_semrush_job(client: httpx.AsyncClient, token: dict, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """Enqueue the semrush data job directly via the worker endpoint."""
    logger.info(f"Directly enqueueing semrush data job for brief {brief_id} with force={force}")
    
    try:
        # Call the worker endpoint
        worker_url = f"/worker/enqueue-job/"
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        
        # Use the new optimized semrush data function
        job_data = {
            "function": "process_semrush_data",  # Using our new optimized function
            "args": [brief_id],
            "kwargs": {"force": force}
        }
        
        response = await client.post(worker_url, headers=headers, json=job_data)
        response.raise_for_status()
        result = response.json()
        
        logger.info(f"✅ Job enqueued: {result}")
        return result
            
    except httpx.HTTPError as e:
        error_msg = f"HTTP error calling API: {str(e)}"
        logger.error(error_msg)
        if hasattr(e, 'response') and e.response:
            logger.error(f"Response status: {e.response.status_code}")
            logger.error(f"Response text: {e.response.text}")
        raise
    except Exception as e:
        error_msg = f"Error calling API: {str(e)}"
        logger.error(error_msg)
        raise

async def run_test(brief_id: int, force: bool = False, verify_only: bool = False, fix: bool = False, direct: bool = False) -> None:
    """Run the test for SEMrush data processing."""
    logger.info(f"Starting test for brief ID: {brief_id} with force={force}, verify_only={verify_only}, fix={fix}, direct={direct}")
    start_time = datetime.now(UTC)
    
    if verify_only:
        await verify_keyword_data(brief_id)
        if fix:
            await fix_keyword_data(brief_id)
            await verify_keyword_data(brief_id)  # Verify again after fixing
        return
    
    # Configure client with reasonable timeouts
    timeout = httpx.Timeout(
        connect=30.0,    # connection timeout
        read=60.0,       # increased read timeout
        write=30.0,      # write timeout
        pool=30.0        # pool timeout
    )
    
    try:
        # Create HTTP client
        async with httpx.AsyncClient(
            base_url=BASE_URL,
            follow_redirects=True,
            timeout=timeout
        ) as client:
            # Check if API is available
            try:
                health_check = await client.get("/health")
                health_check.raise_for_status()
                logger.info("✅ API server is available")
            except Exception as e:
                logger.error(f"❌ API server is not available: {str(e)}")
                logger.error("Please make sure the FastAPI server is running on http://localhost:8000")
                return

            # Login
            try:
                logger.info("Logging in as admin...")
                auth_data = await login(client)
                logger.info("✅ Login successful")
            except Exception as e:
                logger.error(f"❌ Login failed: {str(e)}")
                logger.error("Please check your ADMIN_EMAIL and ADMIN_PASSWORD in settings")
                return

            # Process semrush data
            logger.info(f"Processing semrush data for brief {brief_id}...")
            
            if direct:
                # If direct mode is enabled, skip the API endpoint and directly call the worker
                logger.info("Direct mode enabled, calling worker directly...")
                try:
                    job_result = await enqueue_direct_semrush_job(client, auth_data, brief_id, force)
                    logger.info(f"Direct job enqueued: {job_result}")
                    
                    # Wait for the job to complete
                    wait_time = min(WAIT_TIMEOUT, 600)  # Increased to 10 minutes max
                    logger.info(f"Waiting {wait_time} seconds for the job to complete...")
                    await asyncio.sleep(wait_time)
                except Exception as job_error:
                    logger.error(f"❌ Error enqueueing direct job: {str(job_error)}")
            else:
                # Otherwise use the API endpoint
                try:
                    # Method 1: Try the process-section API endpoint
                    result = await process_semrush_data_api(client, auth_data, brief_id, force)
                    logger.info(f"✅ Semrush data processing initiated via API: {result}")
                    
                    # If a task ID was returned, wait for it to complete
                    if "task_id" in result:
                        logger.info(f"Waiting for task {result['task_id']} to complete (timeout: {WAIT_TIMEOUT}s)")
                        task_status = await wait_for_task_completion(client, auth_data, result["task_id"], WAIT_TIMEOUT)
                        if task_status.get("status") == "completed":
                            logger.info("✅ Task completed successfully")
                        else:
                            logger.warning(f"⚠️ Task did not complete successfully: {task_status}")
                            
                            # If API endpoint didn't work well, try direct job enqueueing
                            logger.info("Trying direct worker job enqueueing...")
                            job_result = await enqueue_direct_semrush_job(client, auth_data, brief_id, force)
                            logger.info(f"Direct job enqueued: {job_result}")
                            
                            # Wait for the job to complete (approx)
                            wait_time = min(WAIT_TIMEOUT, 600)  # Increased to 10 minutes max
                            logger.info(f"Waiting {wait_time} seconds for the job to complete...")
                            await asyncio.sleep(wait_time)
                    else:
                        # Wait a reasonable time for processing even if no task_id returned
                        logger.info(f"No task ID returned, waiting {300}s for the job to complete...")
                        await asyncio.sleep(300)  # 5 minutes wait
                except Exception as e:
                    logger.error(f"❌ Error processing semrush data: {str(e)}")
                    
                    # Try direct job enqueueing as fallback
                    try:
                        logger.info("Trying direct worker job enqueueing as fallback...")
                        job_result = await enqueue_direct_semrush_job(client, auth_data, brief_id, force)
                        logger.info(f"Direct job enqueued: {job_result}")
                        
                        # Wait for the job to complete (approx)
                        wait_time = min(WAIT_TIMEOUT, 600)  # Increased to 10 minutes max
                        logger.info(f"Waiting {wait_time} seconds for the job to complete...")
                        await asyncio.sleep(wait_time)
                    except Exception as job_error:
                        logger.error(f"❌ Error enqueueing direct job: {str(job_error)}")
            
            # Verify keyword data
            await verify_keyword_data(brief_id)
            
            # Fix if requested
            if fix:
                await fix_keyword_data(brief_id)
                await verify_keyword_data(brief_id)  # Verify again after fixing
            
            # Print test completed message
            duration = (datetime.now(UTC) - start_time).total_seconds()
            logger.info(f"\n✅ Test completed in {duration:.2f} seconds")
            
    except Exception as e:
        duration = (datetime.now(UTC) - start_time).total_seconds()
        logger.error(f"❌ Test failed after {duration:.2f} seconds: {str(e)}")

def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Test SEMrush data processing and verify keyword data')
    parser.add_argument('--brief-id', type=int, required=True, help='ID of the brief to process')
    parser.add_argument('--force', action='store_true', help='Force reprocessing even if data already exists')
    parser.add_argument('--verify-only', action='store_true', help='Only verify data without processing')
    parser.add_argument('--fix', action='store_true', help='Fix missing data by copying from Keyword to BriefKeyword table')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    parser.add_argument('--base-url', type=str, help='Base URL for API calls')
    parser.add_argument('--direct', action='store_true', help='Skip API endpoint and directly run optimized implementation via worker')
    return parser.parse_args()

async def main():
    """Script entry point."""
    args = parse_args()
    
    # Set up logging level
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.info("Verbose logging enabled")
    
    # Override the base URL if provided
    global BASE_URL
    if args.base_url:
        BASE_URL = args.base_url
        logger.info(f"Using base URL: {BASE_URL}")
    
    # Run the test
    await run_test(
        brief_id=args.brief_id,
        force=args.force,
        verify_only=args.verify_only,
        fix=args.fix,
        direct=args.direct
    )

if __name__ == "__main__":
    asyncio.run(main()) 