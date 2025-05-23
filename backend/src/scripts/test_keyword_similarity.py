#!/usr/bin/env python3
"""
Test script for keyword extraction with focus on cosine similarity.

This script can either:
1. Reprocess the full keyword extraction for an existing brief through the graph orchestrator
2. Run only the keyword embeddings calculation to analyze cosine similarity values

Use the --full-extraction flag to trigger the complete extraction process.
"""
import asyncio
import logging
import sys
import os
from pathlib import Path
from datetime import datetime, UTC
from typing import List, Dict, Any, Optional
import json
import argparse
import tabulate

# Add src directory to Python path
src_dir = str(Path(__file__).parent.parent)
sys.path.insert(0, src_dir)

from httpx import AsyncClient, HTTPError
from sqlalchemy import select, func, desc
from arq.connections import RedisSettings, create_pool

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefKeyword, Keyword, TrackedPage, PageSnapshot
from src.app.models.serp import SerpQuery, SerpEntry, CompetitorPage, CompetitorSnapshot
from src.app.core.utils.redis_helpers import update_task_status, check_key_type
from src.app.core.worker.constants import queue_name

# Enhanced logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('test_keyword_similarity.log')
    ]
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "http://localhost:8000/api/v1"
ADMIN_EMAIL = settings.ADMIN_EMAIL
ADMIN_PASSWORD = settings.ADMIN_PASSWORD

class TestStats:
    """Track test statistics for keyword cosine similarity testing."""
    def __init__(self):
        self.brief_id = None
        self.total_keywords = 0
        self.keywords_with_similarity = 0
        self.highest_similarity = 0.0
        self.lowest_similarity = 1.0
        self.average_similarity = 0.0
        self.errors = []
        self.start_time = datetime.now(UTC)
    
    def print_summary(self):
        """Print a summary of the test results."""
        duration = (datetime.now(UTC) - self.start_time).total_seconds()
        logger.info("\n=== Test Summary ===")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(f"Brief ID: {self.brief_id}")
        logger.info(f"Total Keywords: {self.total_keywords}")
        logger.info(f"Keywords with Similarity Score: {self.keywords_with_similarity}")
        
        if self.keywords_with_similarity > 0:
            logger.info(f"Highest Similarity: {self.highest_similarity:.4f}")
            logger.info(f"Lowest Similarity: {self.lowest_similarity:.4f}")
            logger.info(f"Average Similarity: {self.average_similarity:.4f}")
        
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

async def check_brief_focus_keyword(brief_id: int) -> str:
    """Check that the brief exists and get its focus keyword."""
    async with async_session() as session:
        brief = await session.get(Brief, brief_id)
        if not brief:
            raise ValueError(f"Brief with ID {brief_id} not found")
        
        if not brief.focus_keyword:
            raise ValueError(f"Brief {brief_id} has no focus keyword")
            
        logger.info(f"Brief {brief_id} focus keyword: {brief.focus_keyword}")
        return brief.focus_keyword

async def process_full_keyword_extraction(client: AsyncClient, token: dict, brief_id: int):
    """Process the full keyword extraction using the graph orchestrator."""
    logger.info(f"Processing full keyword extraction via graph orchestrator for brief {brief_id}")
    
    try:
        # First try the specific task graph endpoint with only keyword extraction
        try:
            response = await client.post(
                f"/seo/briefs/{brief_id}/run-task-graph",
                headers={"Authorization": f"Bearer {token['access_token']}"},
                json={"tasks": ["keyword_extraction"]}
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Task graph API result: {result}")
            return result
        except HTTPError as he:
            if he.response.status_code == 404:
                logger.warning("Task graph endpoint not found, trying alternative methods...")
            else:
                raise
        
        # Try the alternative process endpoint with specific graph parameter
        try:
            response = await client.post(
                f"/seo/briefs/{brief_id}/process",
                headers={"Authorization": f"Bearer {token['access_token']}"},
                json={"use_graph": True, "tasks": ["keyword_extraction"]}
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Process endpoint API result: {result}")
            return result
        except HTTPError as he:
            if he.response.status_code not in [200, 202]:
                logger.warning(f"Process endpoint failed with status {he.response.status_code}, trying direct ARQ job...")
            else:
                raise
        
        # Fall back to direct ARQ job
        redis = await create_pool(RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
            ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
            database=settings.REDIS_DB
        ))
        
        try:
            # First prepare for reprocessing by cleaning previous job keys
            # Import the function from graph_orchestrator.py for consistent cleanup
            from src.app.core.worker.tasks.graph_orchestrator import prepare_for_reprocessing
            cleaned_keys = await prepare_for_reprocessing(redis, brief_id)
            logger.info(f"Cleaned {cleaned_keys} previous job keys for brief {brief_id}")
            
            # Use a deterministic job ID for consistent tracking
            job_id = f"keyword_extraction_{brief_id}"
            job = await redis.enqueue_job(
                'process_keyword_extraction_for_graph',
                brief_id,
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            logger.info(f"Submitted direct keyword extraction job {job_id} to ARQ")
            return {"status": "submitted", "job_id": job_id}
        finally:
            await redis.aclose()
            
    except Exception as e:
        logger.error(f"Failed to process full keyword extraction: {e}")
        raise

async def process_keywords_embeddings(client: AsyncClient, token: dict, brief_id: int):
    """Process keyword embeddings specifically."""
    logger.info(f"Processing keyword embeddings for brief {brief_id}")
    
    try:
        # First try the dedicated embeddings endpoint if it exists
        try:
            response = await client.post(
                f"/seo/briefs/{brief_id}/process-keyword-embeddings",
                headers={"Authorization": f"Bearer {token['access_token']}"}
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Embeddings API result: {result}")
            return result
        except HTTPError as he:
            if he.response.status_code == 404:
                logger.warning("Embeddings endpoint not found, trying task graph...")
            else:
                raise
        
        # Try the task-graph endpoint
        try:
            response = await client.post(
                f"/seo/briefs/{brief_id}/run-task-graph",
                headers={"Authorization": f"Bearer {token['access_token']}"},
                json={"tasks": ["get_keyword_embeddings"]}
            )
            response.raise_for_status()
            result = response.json()
            logger.info(f"Task graph API result: {result}")
            return result
        except HTTPError as he:
            if he.response.status_code == 404:
                logger.warning("Task graph endpoint not found, trying direct ARQ job...")
            else:
                raise
        
        # Fall back to direct ARQ job
        redis = await create_pool(RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
            ssl=settings.REDIS_QUEUE_SSL_ENABLED,
            database=settings.REDIS_DB
        ))
        
        try:
            job_id = f"test_keyword_embeddings_{brief_id}_{datetime.now(UTC).timestamp()}"
            job = await redis.enqueue_job(
                'get_keyword_embeddings',
                brief_id,
                _queue_name=queue_name,
                _job_id=job_id
            )
            
            logger.info(f"Submitted direct embeddings job {job_id} to ARQ")
            return {"status": "submitted", "job_id": job_id}
        finally:
            await redis.aclose()
            
    except Exception as e:
        logger.error(f"Failed to process keyword embeddings: {e}")
        raise

async def wait_for_keyword_extraction_completion(brief_id: int, timeout: int = 600):
    """Wait for full keyword extraction to complete."""
    logger.info(f"Waiting for keyword extraction to complete for brief {brief_id} (timeout: {timeout}s)")
    
    start_time = asyncio.get_event_loop().time()
    last_log_time = start_time
    
    # Connect to Redis to check task status
    redis = await create_pool(RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
        database=settings.REDIS_DB
    ))
    
    try:
        # Multiple possible task keys to check
        task_keys = [
            f"task:brief_{brief_id}:keyword_extraction",  # Main task key
            f"task_graph:brief_{brief_id}",               # Graph status key
            f"brief:{brief_id}:task_graph"                # Alternative format
        ]
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Only log every 30 seconds
            current_time = asyncio.get_event_loop().time()
            if current_time - last_log_time > 30:
                logger.info(f"Still waiting for keyword extraction to complete... ({int(current_time - start_time)}s elapsed)")
                last_log_time = current_time
            
            # Check all possible task keys
            task_completed = False
            task_failed = False
            error_message = None
            
            for task_key in task_keys:
                # Use check_key_type for safer Redis operations
                is_valid, task_data = await check_key_type(
                    redis=redis,
                    key=task_key,
                    expected_type="hash",
                    return_default_if_wrong_type=True,
                    default_value={}
                )
                
                if is_valid and task_data:
                    # Check status
                    status = task_data.get(b'status', task_data.get('status', None))
                    status_str = status.decode('utf-8') if isinstance(status, bytes) else status
                    
                    if status_str == "completed":
                        logger.info(f"Keyword extraction task completed for brief {brief_id} (key: {task_key})")
                        task_completed = True
                        break
                    elif status_str == "failed":
                        # Extract error message if available
                        error = task_data.get(b'error', task_data.get('error', None))
                        error_str = error.decode('utf-8') if isinstance(error, bytes) else str(error)
                        logger.error(f"Keyword extraction task failed for brief {brief_id}: {error_str}")
                        task_failed = True
                        error_message = error_str
                        break
                    else:
                        # Still running - check progress
                        progress = task_data.get(b'progress', task_data.get('progress', None))
                        progress_str = progress.decode('utf-8') if isinstance(progress, bytes) else progress
                        logger.debug(f"Task status: {status_str}, progress: {progress_str} (key: {task_key})")
            
            # If any key indicates completion or failure, break the loop
            if task_completed:
                return True
            if task_failed:
                logger.error(f"Task failed: {error_message}")
                return False
            
            # Check database for keyword count since sometimes the Redis keys might be missing
            async with async_session() as session:
                # Count total keywords
                stmt = select(func.count(BriefKeyword.id)).where(
                    BriefKeyword.brief_id == brief_id
                )
                result = await session.execute(stmt)
                keyword_count = result.scalar_one()
                
                # If we have a significant number of keywords, consider the extraction complete
                if keyword_count > 20:  # Arbitrary threshold - adjust as needed
                    logger.info(f"Found {keyword_count} keywords in database, considering extraction complete")
                    return True
            
            await asyncio.sleep(5)
        
        logger.warning(f"Timeout waiting for keyword extraction to complete")
        return False
    
    finally:
        await redis.aclose()

async def wait_for_embeddings_completion(brief_id: int, timeout: int = 300):
    """Wait for keyword embeddings to complete."""
    logger.info(f"Waiting for embeddings to complete for brief {brief_id} (timeout: {timeout}s)")
    
    start_time = asyncio.get_event_loop().time()
    last_log_time = start_time
    
    # Connect to Redis to check task status
    redis = await create_pool(RedisSettings(
        host=settings.REDIS_QUEUE_HOST,
        port=settings.REDIS_QUEUE_PORT,
        username=settings.REDIS_QUEUE_USERNAME if hasattr(settings, 'REDIS_QUEUE_USERNAME') and settings.REDIS_QUEUE_USERNAME else None,
        password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') and settings.REDIS_QUEUE_PASSWORD else None,
        ssl=settings.REDIS_QUEUE_SSL_ENABLED if hasattr(settings, 'REDIS_QUEUE_SSL_ENABLED') and settings.REDIS_QUEUE_SSL_ENABLED else False,
        database=settings.REDIS_DB
    ))
    
    try:
        task_key = f"task:brief_{brief_id}:embeddings"
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            # Only log every 30 seconds
            current_time = asyncio.get_event_loop().time()
            if current_time - last_log_time > 30:
                logger.info(f"Still waiting for embeddings to complete... ({int(current_time - start_time)}s elapsed)")
                last_log_time = current_time
            
            # Check task status in Redis using check_key_type for safer operations
            is_valid, task_data = await check_key_type(
                redis=redis,
                key=task_key,
                expected_type="hash",
                return_default_if_wrong_type=True,
                default_value={}
            )
            
            if is_valid and task_data:
                status = task_data.get(b'status', task_data.get('status', None))
                if status:
                    status_str = status.decode('utf-8') if isinstance(status, bytes) else status
                    if status_str == "completed":
                        logger.info(f"Embeddings task completed for brief {brief_id}")
                        return True
                    elif status_str == "failed":
                        error = task_data.get(b'error', task_data.get('error', None))
                        error_str = error.decode('utf-8') if isinstance(error, bytes) else "Unknown error"
                        logger.error(f"Embeddings task failed for brief {brief_id}: {error_str}")
                        return False
                    else:
                        # Still running, get progress
                        progress = task_data.get(b'progress', task_data.get('progress', None))
                        progress_str = progress.decode('utf-8') if isinstance(progress, bytes) else "unknown"
                        logger.debug(f"Embeddings task status: {status_str}, progress: {progress_str}")
            
            # Check database directly
            async with async_session() as session:
                stmt = select(func.count(BriefKeyword.id)).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.cosine_similarity.isnot(None)
                )
                result = await session.execute(stmt)
                similarity_count = result.scalar_one()
                
                if similarity_count > 0:
                    logger.info(f"Found {similarity_count} keywords with similarity scores")
                    return True
            
            await asyncio.sleep(5)
        
        logger.warning(f"Timeout waiting for embeddings to complete")
        return False
        
    finally:
        await redis.aclose()

async def analyze_keyword_similarity(brief_id: int, stats: TestStats, limit: int = 100):
    """Analyze keyword similarity scores in the database."""
    logger.info(f"Analyzing keyword similarity for brief {brief_id}")
    
    try:
        async with async_session() as session:
            # Get focus keyword
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            focus_keyword = brief.focus_keyword
            logger.info(f"Focus keyword: {focus_keyword}")
            
            # Count total keywords
            stmt = select(func.count(BriefKeyword.id)).where(
                BriefKeyword.brief_id == brief_id
            )
            result = await session.execute(stmt)
            total_count = result.scalar_one()
            stats.total_keywords = total_count
            
            # Count keywords with similarity scores
            stmt = select(func.count(BriefKeyword.id)).where(
                BriefKeyword.brief_id == brief_id,
                BriefKeyword.cosine_similarity.isnot(None)
            )
            result = await session.execute(stmt)
            similarity_count = result.scalar_one()
            stats.keywords_with_similarity = similarity_count
            
            if similarity_count == 0:
                logger.warning("No keywords with similarity scores found")
                return
            
            # Get similarity statistics
            stmt = select(
                func.avg(BriefKeyword.cosine_similarity),
                func.min(BriefKeyword.cosine_similarity),
                func.max(BriefKeyword.cosine_similarity)
            ).where(
                BriefKeyword.brief_id == brief_id,
                BriefKeyword.cosine_similarity.isnot(None)
            )
            result = await session.execute(stmt)
            avg_sim, min_sim, max_sim = result.one()
            
            stats.average_similarity = avg_sim
            stats.lowest_similarity = min_sim
            stats.highest_similarity = max_sim
            
            logger.info(f"Similarity statistics:")
            logger.info(f"  Total keywords: {total_count}")
            logger.info(f"  Keywords with similarity: {similarity_count} ({similarity_count/total_count*100:.1f}%)")
            logger.info(f"  Average similarity: {avg_sim:.4f}")
            logger.info(f"  Minimum similarity: {min_sim:.4f}")
            logger.info(f"  Maximum similarity: {max_sim:.4f}")
            
            # Get top keywords by similarity
            stmt = (
                select(Keyword.keyword_text, BriefKeyword.cosine_similarity, BriefKeyword.source)
                .join(BriefKeyword, BriefKeyword.keyword_id == Keyword.id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.cosine_similarity.isnot(None)
                )
                .order_by(desc(BriefKeyword.cosine_similarity))
                .limit(limit // 2)  # Get half from top
            )
            result = await session.execute(stmt)
            top_keywords = result.all()
            
            # Get bottom keywords by similarity
            stmt = (
                select(Keyword.keyword_text, BriefKeyword.cosine_similarity, BriefKeyword.source)
                .join(BriefKeyword, BriefKeyword.keyword_id == Keyword.id)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.cosine_similarity.isnot(None)
                )
                .order_by(BriefKeyword.cosine_similarity)
                .limit(limit // 2)  # Get half from bottom
            )
            result = await session.execute(stmt)
            bottom_keywords = result.all()
            
            # Display results
            logger.info(f"\nTop {len(top_keywords)} keywords by similarity:")
            table_data = [(kw, f"{sim:.4f}", source) for kw, sim, source in top_keywords]
            logger.info("\n" + tabulate.tabulate(table_data, headers=["Keyword", "Similarity", "Source"]))
            
            logger.info(f"\nBottom {len(bottom_keywords)} keywords by similarity:")
            table_data = [(kw, f"{sim:.4f}", source) for kw, sim, source in bottom_keywords]
            logger.info("\n" + tabulate.tabulate(table_data, headers=["Keyword", "Similarity", "Source"]))
            
    except Exception as e:
        logger.error(f"Error analyzing keyword similarity: {e}")
        stats.errors.append(f"Similarity analysis error: {str(e)}")

async def run_keyword_test(brief_id: int, full_extraction: bool = False, limit: int = 20):
    """Run the keyword extraction and analysis test."""
    stats = TestStats()
    stats.brief_id = brief_id
    client = AsyncClient(base_url=BASE_URL)
    
    try:
        # Check that the brief exists and has a focus keyword
        focus_keyword = await check_brief_focus_keyword(brief_id)
        
        # Login
        token = await login(client)
        
        if full_extraction:
            # Process full keyword extraction via graph orchestrator
            logger.info(f"Running full keyword extraction for brief {brief_id}")
            result = await process_full_keyword_extraction(client, token, brief_id)
            
            # Wait for keyword extraction to complete
            logger.info("Waiting for keyword extraction to complete...")
            completed = await wait_for_keyword_extraction_completion(brief_id, timeout=600)  # 10 minutes timeout
            
            if not completed:
                logger.warning("Keyword extraction did not complete within timeout")
                stats.errors.append("Keyword extraction did not complete within timeout")
                
            # Check embeddings specifically
            embeddings_completion = await wait_for_embeddings_completion(brief_id, timeout=60)
            if not embeddings_completion:
                logger.warning("Embeddings calculation did not complete")
                stats.errors.append("Embeddings calculation did not complete")
        else:
            # Just process keyword embeddings
            logger.info(f"Running embeddings calculation only for brief {brief_id}")
            result = await process_keywords_embeddings(client, token, brief_id)
            
            # Wait for embeddings to complete
            completed = await wait_for_embeddings_completion(brief_id, timeout=300)  # 5 minutes timeout
            
            if not completed:
                logger.warning("Embeddings calculation did not complete within timeout")
                stats.errors.append("Embeddings calculation did not complete within timeout")
        
        # Analyze keyword similarity
        await analyze_keyword_similarity(brief_id, stats, limit)
        
        return stats
        
    except Exception as e:
        logger.error(f"Test error: {e}")
        stats.errors.append(str(e))
        return stats
    finally:
        await client.aclose()

def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Test keyword similarity with cosine similarity metrics')
    parser.add_argument('--brief-id', type=int, required=True, help='ID of the brief to analyze')
    parser.add_argument('--limit', type=int, default=20, help='Number of top/bottom keywords to display')
    parser.add_argument('--verbose', '-v', action='store_true', help='Enable verbose logging')
    parser.add_argument('--full-extraction', '-f', action='store_true', 
                        help='Run full keyword extraction instead of just embeddings calculation')
    return parser.parse_args()

async def main():
    """Script entry point."""
    args = parse_args()
    
    # Set up logging level
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.info("Verbose logging enabled")
    
    logger.info(f"Starting keyword similarity test for brief ID: {args.brief_id}")
    logger.info(f"Mode: {'Full keyword extraction' if args.full_extraction else 'Embeddings calculation only'}")
    
    # Run the test
    stats = await run_keyword_test(
        brief_id=args.brief_id, 
        full_extraction=args.full_extraction,
        limit=args.limit
    )
    
    # Print summary
    stats.print_summary()

if __name__ == "__main__":
    # Make sure tabulate is installed
    try:
        import tabulate
    except ImportError:
        print("The 'tabulate' package is required for this script.")
        print("Install it with: pip install tabulate")
        sys.exit(1)
    
    asyncio.run(main()) 