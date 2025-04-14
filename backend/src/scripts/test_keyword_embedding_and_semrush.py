#!/usr/bin/env python3
"""
Test script for running complete keyword extraction with all subtasks.

This script:
1. Logs in to the API
2. Calls the process-section API endpoint for keyword_extraction
3. This triggers the entire graph-based process including cosine similarity and SEMrush data

Usage:
    poetry run python src/scripts/test_keyword_embedding_and_semrush.py --brief-id <brief_id> [--force]
"""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC
from typing import Dict, Any
import json
import argparse
import httpx
import uuid

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from src.app.core.config import settings

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_keyword_extraction.log')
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

async def process_keyword_extraction(client: httpx.AsyncClient, token: dict, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """Call the process-section API endpoint to trigger keyword_extraction processing."""
    logger.info(f"Calling API to process keyword_extraction section for brief {brief_id} with force={force}")
    
    try:
        # Generate a timestamp-based job_id to avoid conflicts
        timestamp = int(datetime.now().timestamp())
        job_id = f"keyword_extraction_{brief_id}_{timestamp}"
        
        # Call the process-section endpoint for keyword_extraction
        process_url = f"/seo/briefs/{brief_id}/process-section/keyword_extraction"
        headers = {"Authorization": f"Bearer {token['access_token']}"}
        
        # Add force parameter if needed
        params = {}
        if force:
            params["force"] = "true"
        
        process_response = await client.post(process_url, headers=headers, params=params)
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

async def run_test(brief_id: int, force: bool = False) -> None:
    """Run the complete test using the frontend API."""
    logger.info(f"Starting test for brief ID: {brief_id} with force={force}")
    start_time = datetime.now(UTC)
    
    # Configure client with reasonable timeouts
    timeout = httpx.Timeout(
        connect=30.0,  # connection timeout
        read=30.0,     # read timeout
        write=30.0,    # write timeout
        pool=30.0      # pool timeout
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

            # Process keyword extraction
            logger.info(f"Processing keyword extraction for brief {brief_id}...")
            result = await process_keyword_extraction(client, auth_data, brief_id, force)
            logger.info(f"✅ Keyword extraction initiated successfully: {result}")
            
            # Print test completed message
            duration = (datetime.now(UTC) - start_time).total_seconds()
            logger.info(f"\n✅ Test completed in {duration:.2f} seconds")
            logger.info(f"Keyword extraction process has been triggered for brief {brief_id}")
            logger.info("The worker will now process:")
            logger.info("1. Keyword embeddings (for cosine similarity)")
            logger.info("2. SEMrush data (for KD and volume)")
            logger.info("The results will be stored in the database")
        
    except Exception as e:
        duration = (datetime.now(UTC) - start_time).total_seconds()
        logger.error(f"❌ Test failed after {duration:.2f} seconds: {str(e)}")

def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Test complete keyword extraction with all subtasks')
    parser.add_argument('--brief-id', type=int, required=True, help='ID of the brief to process')
    parser.add_argument('--force', action='store_true', help='Force reprocessing even if data already exists')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    parser.add_argument('--base-url', type=str, help='Base URL for API calls')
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
    await run_test(brief_id=args.brief_id, force=args.force)

if __name__ == "__main__":
    asyncio.run(main()) 