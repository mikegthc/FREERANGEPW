#!/usr/bin/env python3
"""
Test script for running keyword tasks through the ARQ worker.

This script tests both direct worker task calls and also API-triggered tasks
to verify that the keyword extraction and processing pipeline works correctly.
"""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC, timedelta
from typing import List, Dict, Any, Optional
import json
import random
import argparse
import subprocess
import threading
import time

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, HTTPError
from sqlalchemy import select, func, desc
from arq.connections import RedisSettings, create_pool
import httpx

from src.app.core.config import settings
from src.app.core.db.database import async_session, engine
from src.app.models.seo import Brief, BriefKeyword, Keyword, TrackedPage, PageSnapshot
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot
from src.app.core.utils.redis_helpers import safe_hmset, safe_hgetall, update_task_status
from src.app.core.worker.constants import queue_name

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_keyword_tasks.log')
    ]
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

# Test Brief Data
TEST_BRIEF = {
    "title": "AI Marketing Tools - English",
    "description": "Test brief for keyword extraction testing",
    "status": "draft",
    "priority": 1,
    "focus_keyword": "ai marketing tools",
    "country": "US",
    "language": "EN",
    "url": "https://example.com/ai-marketing-tools",
    "page_type": "service",
    "brief_metadata": {
        "target_audience": "Marketing professionals looking for AI tools",
        "competitors": [
            "marketo.com",
            "hubspot.com",
            "mailchimp.com"
        ],
        "market_segment": "Marketing Technology",
        "content_goals": [
            "Explain AI marketing tools benefits",
            "Compare different AI marketing solutions",
            "Show ROI of AI in marketing"
        ]
    }
}

class TestStats:
    """Track test statistics."""
    def __init__(self):
        self.brief_id = None
        self.keywords_extracted = 0
        self.keywords_scored = 0
        self.errors = []
        self.start_time = datetime.now(UTC)
    
    def print_summary(self):
        duration = (datetime.now(UTC) - self.start_time).total_seconds()
        logger.info("\n=== Test Summary ===")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(f"Brief ID: {self.brief_id}")
        logger.info(f"Keywords Extracted: {self.keywords_extracted}")
        logger.info(f"Keywords Scored: {self.keywords_scored}")
        if self.errors:
            logger.info(f"Errors ({len(self.errors)}):")
            for i, error in enumerate(self.errors, 1):
                logger.info(f"  {i}. {error}")
        else:
            logger.info("No errors occurred")

async def login(client: AsyncClient) -> dict:
    """Login as admin user."""
    login_data = {
        "email": settings.ADMIN_EMAIL,
        "password": settings.ADMIN_PASSWORD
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

async def get_current_user_info(client: AsyncClient, token: dict) -> dict:
    """Get current user info including default tenant."""
    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token['access_token']}"}
    )
    response.raise_for_status()
    return response.json()

async def get_tenant_id(client: AsyncClient, token: dict, country_code="US") -> int:
    """Get a suitable tenant ID."""
    try:
        # Get all tenants
        response = await client.get(
            "/seo/tenants",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        response.raise_for_status()
        tenants = response.json()
        
        # Find a tenant by country code
        target_tenant = next((t for t in tenants if t.get("country_code") == country_code), None)
        
        # If not found, just use the first tenant
        if not target_tenant and tenants:
            target_tenant = tenants[0]
            
        if not target_tenant:
            raise ValueError("No tenants found. Please run create_first_superuser.py first to setup test data.")
            
        return target_tenant["id"]
    except Exception as e:
        logger.error(f"Failed to get tenant: {str(e)}")
        raise

async def create_brief(client: AsyncClient, token: dict, brief_data: dict) -> dict:
    """Create a new SEO brief."""
    try:
        # Get tenant ID
        tenant_id = await get_tenant_id(client, token)
        
        # Get current user info to get user ID
        user_info = await get_current_user_info(client, token)
        
        # Add tenant_id and created_by_id to brief data
        doc_data = {
            **brief_data,  # Include all brief data
            "created_by_id": user_info["id"],
            "tenant_id": tenant_id
        }
        
        response = await client.post(
            "/seo/briefs",
            headers={"Authorization": f"Bearer {token['access_token']}"},
            json=doc_data
        )
        response.raise_for_status()
        brief = response.json()
        logger.info(f"Created brief: {brief['title']} (ID: {brief['id']})")
        return brief
            
    except httpx.HTTPStatusError as e:
        logger.error(f"Failed to create brief: {str(e)}")
        logger.error(f"Response status: {e.response.status_code}")
        logger.error(f"Response text: {e.response.text}")
        if 'doc_data' in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error creating brief: {str(e)}")
        if 'doc_data' in locals():
            logger.error(f"Request data: {json.dumps(doc_data, indent=2)}")
        raise

async def check_worker_health() -> bool:
    """Check if ARQ worker is healthy."""
    try:
        redis = await create_pool(RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
            ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
            database=settings.REDIS_DB
        ))
        
        # Try multiple possible health keys - different workers might use different patterns
        possible_keys = [
            'arq:worker:health',                  # Default
            'arq:worker:default:health',          # Named worker with 'default'
            f'arq:worker:{queue_name}:health',    # Named worker with queue name
            'arq:graph-worker:health'             # Graph worker
        ]
        
        for key in possible_keys:
            health = await redis.get(key)
            if health is not None:
                logger.info(f"Worker health found with key: {key}")
                await redis.aclose()
                return True
        
        logger.error("No worker health key found. Checked keys: " + ", ".join(possible_keys))
        await redis.aclose()
        return False
    except Exception as e:
        logger.error(f"Failed to check worker health: {e}")
        return False

async def submit_direct_keyword_extraction(redis, brief_id: int) -> dict:
    """Submit keyword extraction task directly via ARQ."""
    logger.info(f"Submitting keyword extraction for brief {brief_id} directly to ARQ")
    
    job_id = f"test_keyword_extraction_{brief_id}_{datetime.now(UTC).timestamp()}"
    try:
        job = await redis.enqueue_job(
            'extract_keywords',
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        logger.info(f"Submitted job {job_id} to ARQ")
        return job
    except Exception as e:
        logger.error(f"Failed to submit job to ARQ: {e}")
        raise

async def submit_api_keyword_extraction(client: AsyncClient, token: dict, brief_id: int) -> dict:
    """Submit keyword extraction task via API."""
    logger.info(f"Submitting keyword extraction for brief {brief_id} via API")
    
    try:
        response = await client.post(
            f"/seo/briefs/{brief_id}/extract-keywords",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        
        if response.status_code != 200:
            logger.error(f"API call failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()
            
        result = response.json()
        logger.info(f"API result: {result}")
        return result
    except Exception as e:
        logger.error(f"Failed to submit keyword extraction via API: {e}")
        raise

async def wait_for_arq_job(redis, job, timeout: int = 300):
    """Wait for ARQ job to complete with timeout."""
    logger.info(f"Waiting for job {job.job_id} to complete (timeout: {timeout}s)")
    
    start_time = asyncio.get_event_loop().time()
    last_log_time = start_time
    
    while asyncio.get_event_loop().time() - start_time < timeout:
        # Get job status
        try:
            # Only log progress every 30 seconds to reduce noise
            current_time = asyncio.get_event_loop().time()
            if current_time - last_log_time > 30:
                logger.info(f"Still waiting for job {job.job_id}... ({int(current_time - start_time)}s elapsed)")
                last_log_time = current_time
            
            # Check for job status
            job_in_queue = await redis.zscore("arq:queue", job.job_id)
            if job_in_queue is not None:
                # Job is still in queue, waiting to be processed
                await asyncio.sleep(5)
                continue
                
            # Check if job is being processed
            job_key = f"arq:job:{job.job_id}"
            job_exists = await redis.exists(job_key)
            
            # Check for result (indicates job is done)
            result_key = f"arq:result:{job.job_id}"
            result_exists = await redis.exists(result_key)
            
            if result_exists:
                # Job completed, try to get result
                result = await redis.get(result_key)
                logger.info(f"Job {job.job_id} completed")
                
                if result:
                    try:
                        return result.decode('utf-8')
                    except:
                        # If we can't decode it, that's ok - the job still completed
                        return "Job completed but result not decodable"
                else:
                    return "Job completed with no result"
            
            elif not job_exists and not job_in_queue:
                # Neither job nor result exists - this might mean the job failed or was removed
                logger.warning(f"Job {job.job_id} no longer exists in Redis and has no result")
                return "Job completed but no result found"
                
            # If we get here, the job is still running or in an unknown state
            await asyncio.sleep(5)
            
        except Exception as e:
            logger.error(f"Error checking job status: {e}")
            await asyncio.sleep(5)
    
    logger.warning(f"Timeout waiting for job {job.job_id}")
    return None

async def check_keyword_extraction_results(brief_id: int, stats: TestStats):
    """Check database for keyword extraction results."""
    logger.info(f"Checking database for keyword extraction results for brief {brief_id}")
    
    try:
        async with async_session() as session:
            # Query for keywords
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id)
            result = await session.execute(stmt)
            brief_keywords = result.scalars().all()
            
            if not brief_keywords:
                logger.warning(f"No keywords found for brief {brief_id}")
                stats.errors.append(f"No keywords found for brief {brief_id}")
                return False
            
            # Count keywords
            logger.info(f"Found {len(brief_keywords)} keywords for brief {brief_id}")
            stats.keywords_extracted = len(brief_keywords)
            
            # Check if we have scored keywords
            scored_keywords = [k for k in brief_keywords if k.score is not None]
            stats.keywords_scored = len(scored_keywords)
            logger.info(f"Found {stats.keywords_scored} scored keywords for brief {brief_id}")
            
            # Check if we have suggested keywords
            suggested_keywords = [k for k in brief_keywords if k.suggested]
            logger.info(f"Found {len(suggested_keywords)} suggested keywords for brief {brief_id}")
            
            # Log some examples
            logger.info("Keyword examples:")
            sample_size = min(10, len(brief_keywords))
            sample_keywords = random.sample(brief_keywords, sample_size)
            
            for i, bk in enumerate(sample_keywords, 1):
                # Get the keyword text
                stmt = select(Keyword).where(Keyword.id == bk.keyword_id)
                result = await session.execute(stmt)
                keyword = result.scalar_one_or_none()
                
                if keyword:
                    logger.info(f"  {i}. '{keyword.keyword_text}' - Score: {bk.score}, Source: {bk.source}")
            
            return True
            
    except Exception as e:
        logger.error(f"Error checking keyword extraction results: {e}")
        stats.errors.append(f"Error checking results: {str(e)}")
        return False

async def check_and_test_tracked_page(client: AsyncClient, token: dict, brief_id: int):
    """Check if brief has a tracked page and test keyword extraction from it."""
    try:
        logger.info(f"Checking for tracked pages for brief {brief_id}")
        
        async with async_session() as session:
            # Get tracked pages
            stmt = select(TrackedPage).where(TrackedPage.brief_id == brief_id)
            result = await session.execute(stmt)
            tracked_pages = result.scalars().all()
            
            if not tracked_pages:
                logger.info(f"No tracked pages found for brief {brief_id}")
                return
            
            logger.info(f"Found {len(tracked_pages)} tracked pages for brief {brief_id}")
            
            # Get the most recent page snapshot
            for tracked_page in tracked_pages:
                stmt = (
                    select(PageSnapshot)
                    .where(PageSnapshot.tracked_page_id == tracked_page.id)
                    .order_by(desc(PageSnapshot.scraped_at))
                    .limit(1)
                )
                result = await session.execute(stmt)
                snapshot = result.scalar_one_or_none()
                
                if snapshot:
                    logger.info(f"Found snapshot for tracked page {tracked_page.id}: {snapshot.id}")
                    
                    # Test keyword extraction from snapshot
                    redis = await create_pool(RedisSettings(
                        host=settings.REDIS_QUEUE_HOST,
                        port=settings.REDIS_QUEUE_PORT,
                        username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
                        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
                        ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
                        database=settings.REDIS_DB
                    ))
                    
                    job_id = f"test_snapshot_extraction_{snapshot.id}_{datetime.now(UTC).timestamp()}"
                    logger.info(f"Submitting snapshot extraction job with ID: {job_id}")
                    
                    try:
                        job = await redis.enqueue_job(
                            'extract_keywords_from_snapshot',
                            snapshot.id,
                            brief_id,
                            source='tracked_page',
                            _queue_name=queue_name,
                            _job_id=job_id
                        )
                        
                        logger.info(f"Waiting for snapshot extraction job to complete")
                        await wait_for_arq_job(redis, job, 180)
                        
                        # Check for task status in Redis
                        task_key = f"task:snapshot_{snapshot.id}:keyword_extraction"
                        task_data = await safe_hgetall(redis, task_key, {})
                        
                        logger.info(f"Snapshot extraction task status: {task_data.get('status', 'unknown')}")
                        if task_data.get('status') == 'completed':
                            logger.info("✅ Snapshot keyword extraction completed successfully")
                        else:
                            logger.warning(f"Snapshot extraction not completed: {task_data}")
                            
                    except Exception as e:
                        logger.error(f"Error in snapshot extraction: {e}")
                    finally:
                        await redis.aclose()
                    
                    break
                else:
                    logger.warning(f"No snapshot found for tracked page {tracked_page.id}")
                
    except Exception as e:
        logger.error(f"Error checking tracked pages: {e}")

async def test_semrush_related_keywords(redis, brief_id: int):
    """Test Semrush related keywords extraction."""
    logger.info(f"Testing Semrush related keywords for brief {brief_id}")
    
    job_id = f"test_semrush_related_{brief_id}_{datetime.now(UTC).timestamp()}"
    try:
        job = await redis.enqueue_job(
            'get_related_keywords_semrush',
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        logger.info(f"Submitted Semrush job {job_id} to ARQ")
        result = await wait_for_arq_job(redis, job, 180)
        
        logger.info(f"Semrush job result: {result}")
        return result
    except Exception as e:
        logger.error(f"Failed to submit Semrush job to ARQ: {e}")
        return None

async def test_brief_processing_api(client: AsyncClient, token: dict, brief_id: int):
    """Test brief processing via API."""
    logger.info(f"Testing brief processing via API for brief {brief_id}")
    
    try:
        response = await client.post(
            f"/seo/briefs/{brief_id}/process",
            headers={"Authorization": f"Bearer {token['access_token']}"}
        )
        
        if response.status_code != 200:
            logger.error(f"API call failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()
            
        result = response.json()
        logger.info(f"API result: {result}")
        return result
    except Exception as e:
        logger.error(f"Failed to process brief via API: {e}")
        raise

async def list_running_workers(redis) -> List[str]:
    """List all running workers by checking for health keys."""
    workers = []
    
    try:
        # Use pattern matching to find all worker health keys
        health_keys = await redis.keys('arq:worker:*:health')
        for key in health_keys:
            key_str = key.decode('utf-8') if isinstance(key, bytes) else key
            worker_name = key_str.split(':')[2]  # Extract worker name from key pattern
            workers.append(worker_name)
            
        # Also check for the default health key
        default_health = await redis.get('arq:worker:health')
        if default_health is not None:
            workers.append("default")
            
        return workers
    except Exception as e:
        logger.error(f"Error listing workers: {e}")
        return []

async def check_queue_status(redis):
    """Check the ARQ queue status."""
    try:
        # Check queue length
        queue_length = await redis.llen(f'arq:queue:{queue_name}')
        logger.info(f"ARQ queue length: {queue_length}")
        
        # Check if any jobs are in the queue
        queue_jobs = await redis.zrange('arq:queue', 0, -1)
        if queue_jobs:
            job_count = len(queue_jobs)
            logger.info(f"Found {job_count} jobs in the queue")
            
            # Show first few jobs for debugging
            sample_size = min(5, job_count)
            sample_jobs = queue_jobs[:sample_size]
            logger.debug(f"Sample jobs: {[job.decode('utf-8') if isinstance(job, bytes) else job for job in sample_jobs]}")
        else:
            logger.info("No jobs in queue")
        
        return True
    except Exception as e:
        logger.error(f"Error checking queue status: {e}")
        return False

async def detect_health_key_pattern(redis) -> Optional[str]:
    """Try to detect the health key pattern used by the worker by checking Redis."""
    logger.info("Detecting worker health key pattern...")
    
    try:
        # Try to find all keys that might be health keys
        all_keys = await redis.keys('arq:*health*')
        health_keys = [key.decode('utf-8') if isinstance(key, bytes) else key for key in all_keys]
        
        if health_keys:
            logger.info(f"Found {len(health_keys)} possible health keys: {health_keys}")
            return health_keys[0]  # Return the first one
            
        # Try more specific patterns
        for pattern in ['arq:worker:*:health', 'arq:*:health', 'arq:*:*:health']:
            keys = await redis.keys(pattern)
            if keys:
                key = keys[0].decode('utf-8') if isinstance(keys[0], bytes) else keys[0]
                logger.info(f"Found health key with pattern {pattern}: {key}")
                return key
        
        logger.warning("No health keys found in Redis")
        return None
    except Exception as e:
        logger.error(f"Error detecting health key pattern: {e}")
        return None

async def test_graph_execution(client: AsyncClient, token: dict, brief_id: int):
    """Test graph-based task execution."""
    logger.info(f"Testing graph execution for brief {brief_id}")
    
    try:
        # First, try with the task-graph endpoint
        try:
            response = await client.post(
                f"/seo/briefs/{brief_id}/run-task-graph",
                headers={"Authorization": f"Bearer {token['access_token']}"},
                json={"tasks": ["keyword_extraction", "keyword_placement"]}
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Graph execution API result: {result}")
            return result
        except HTTPError as he:
            if he.response.status_code == 404:
                logger.warning("Graph endpoint not found, trying process endpoint with graph parameter...")
            else:
                raise
        
        # Alternative: use the process endpoint with graph parameter
        response = await client.post(
            f"/seo/briefs/{brief_id}/process",
            headers={"Authorization": f"Bearer {token['access_token']}"},
            json={"use_graph": True, "tasks": ["keyword_extraction", "keyword_placement"]}
        )
        
        if response.status_code != 200:
            logger.error(f"API call failed with status {response.status_code}")
            logger.error(f"Response: {response.text}")
            response.raise_for_status()
            
        result = response.json()
        logger.info(f"Graph execution API result using process endpoint: {result}")
        return result
    except Exception as e:
        logger.error(f"Failed to run graph execution: {e}")
        raise

async def run_keyword_test(use_api=False, brief_id=None):
    """Run the keyword extraction test."""
    stats = TestStats()
    client = AsyncClient(base_url=BASE_URL)
    token = None
    redis = None
    
    try:
        # Initialize redis connection pool
        redis = await create_pool(RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
            ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
            database=settings.REDIS_DB
        ))
        
        # Check queue status
        await check_queue_status(redis)
        
        # Try to detect health key pattern
        health_key = await detect_health_key_pattern(redis)
        if health_key:
            logger.info(f"Using detected health key: {health_key}")
            # Check if the health key exists and is valid
            health_value = await redis.get(health_key)
            if health_value:
                logger.info(f"Worker is healthy (health key: {health_key})")
                worker_healthy = True
            else:
                logger.warning(f"Health key exists but has no value: {health_key}")
                worker_healthy = False
        else:
            # List running workers for debugging
            workers = await list_running_workers(redis)
            if workers:
                logger.info(f"Found running workers: {', '.join(workers)}")
                worker_healthy = True
            else:
                logger.warning("No running workers found in Redis")
                
                # Check worker health with multiple patterns
                worker_healthy = await check_worker_health()
        
        if not worker_healthy:
            logger.error("❌ ARQ worker is not healthy. Make sure it's running before testing.")
            return
        
        logger.info("✅ ARQ worker is healthy")
        
        # Login
        token = await login(client)
        
        # Create or use existing brief
        if brief_id:
            logger.info(f"Using existing brief with ID: {brief_id}")
            stats.brief_id = brief_id
            
            # Validate brief exists
            async with async_session() as session:
                brief = await session.get(Brief, brief_id)
                if not brief:
                    logger.error(f"Brief with ID {brief_id} not found in database")
                    return
                
                logger.info(f"Found brief: {brief.title} (focus keyword: {brief.focus_keyword})")
        else:
            # Create new brief
            brief = await create_brief(client, token, TEST_BRIEF)
            brief_id = brief["id"]
            stats.brief_id = brief_id
        
        # Submit keyword extraction task (via API or directly)
        if use_api:
            await submit_api_keyword_extraction(client, token, brief_id)
        else:
            job = await submit_direct_keyword_extraction(redis, brief_id)
            await wait_for_arq_job(redis, job, 300)
        
        # Check for existing tracked pages and test snapshot extraction
        await check_and_test_tracked_page(client, token, brief_id)
        
        # Test Semrush related keywords
        await test_semrush_related_keywords(redis, brief_id)
        
        # Wait a bit for completion
        logger.info("Waiting 30 seconds for tasks to complete...")
        await asyncio.sleep(30)
        
        # Check database for results
        await check_keyword_extraction_results(brief_id, stats)
        
        # If using a new brief, also test API brief processing
        if not use_api and not brief_id:
            await test_brief_processing_api(client, token, brief_id)
            
            # Wait longer for processing to complete
            logger.info("Waiting 60 seconds for brief processing to complete...")
            await asyncio.sleep(60)
            
            # Check results again
            await check_keyword_extraction_results(brief_id, stats)
        
    except Exception as e:
        logger.error(f"Test error: {e}")
        stats.errors.append(str(e))
    finally:
        # Cleanup
        if client:
            await client.aclose()
        if redis:
            await redis.aclose()
        
        # Print summary
        stats.print_summary()

def start_worker_process(startup_wait=15):
    """Start the ARQ worker in a subprocess.
    
    Args:
        startup_wait: Time to wait in seconds for worker to start up
        
    Returns:
        subprocess.Popen object if worker started successfully, None otherwise
    """
    logger.info(f"Starting ARQ worker process (waiting {startup_wait}s for startup)...")
    
    try:
        # Start the worker in a new process
        process = subprocess.Popen(
            ["poetry", "run", "python", "src/scripts/run_graph_worker.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1  # Line buffered
        )
        
        # Create non-blocking readers for stdout and stderr
        def read_output(pipe, log_prefix):
            for line in iter(pipe.readline, ''):
                if not line:
                    break
                logger.debug(f"{log_prefix}: {line.strip()}")
                if "Worker initialized" in line or "Worker started" in line:
                    logger.info(f"Worker startup detected: {line.strip()}")
        
        # Start threads to read output
        stdout_thread = threading.Thread(
            target=read_output, 
            args=(process.stdout, "WORKER_OUT"),
            daemon=True
        )
        stderr_thread = threading.Thread(
            target=read_output, 
            args=(process.stderr, "WORKER_ERR"),
            daemon=True
        )
        stdout_thread.start()
        stderr_thread.start()
        
        # Wait for worker to start up
        logger.info(f"Waiting {startup_wait} seconds for worker to initialize...")
        for i in range(startup_wait):
            # Check if process has exited
            if process.poll() is not None:
                logger.error(f"Worker process exited with code {process.returncode}")
                return None
            
            # Every 5 seconds, log that we're still waiting
            if i % 5 == 0 and i > 0:
                logger.info(f"Still waiting for worker to start... ({i}/{startup_wait}s)")
            
            time.sleep(1)
        
        # Check if process is still running
        if process.poll() is not None:
            logger.error(f"Worker process exited with code {process.returncode}")
            return None
        
        logger.info("ARQ worker process started successfully")
        return process
    except Exception as e:
        logger.error(f"Failed to start worker process: {e}")
        return None

def stop_worker_process(process):
    """Stop the ARQ worker process."""
    if process:
        logger.info("Stopping ARQ worker process...")
        process.terminate()
        try:
            process.wait(timeout=5)
            logger.info("ARQ worker process stopped")
        except subprocess.TimeoutExpired:
            logger.warning("Worker process did not terminate gracefully, killing...")
            process.kill()
            process.wait()
            logger.info("ARQ worker process killed")

def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Test keyword tasks')
    parser.add_argument('--api', action='store_true', help='Use API to trigger tasks')
    parser.add_argument('--brief-id', type=int, help='Use existing brief ID instead of creating a new one')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    parser.add_argument('--start-worker', action='store_true', help='Start a worker process for testing')
    parser.add_argument('--graph', action='store_true', help='Test graph-based task execution')
    return parser.parse_args()

async def main():
    """Script entry point."""
    args = parse_args()
    
    # Set up logging level
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.info("Verbose logging enabled")
    
    logger.info("Starting keyword task test")
    logger.info(f"Using API: {args.api}")
    logger.info(f"Brief ID: {args.brief_id if args.brief_id else 'Creating new'}")
    logger.info(f"Graph mode: {args.graph}")
    
    worker_process = None
    if args.start_worker:
        worker_process = start_worker_process()
    
    try:
        if args.graph and args.brief_id:
            # Special mode for graph-based testing
            client = AsyncClient(base_url=BASE_URL)
            try:
                token = await login(client)
                await test_graph_execution(client, token, args.brief_id)
                logger.info("Waiting 30 seconds for tasks to start...")
                await asyncio.sleep(30)
            finally:
                await client.aclose()
        else:
            # Regular task testing
            await run_keyword_test(use_api=args.api, brief_id=args.brief_id)
    finally:
        if worker_process:
            stop_worker_process(worker_process)
    
    logger.info("Test completed")

if __name__ == "__main__":
    asyncio.run(main()) 