#!/usr/bin/env python3
import sys
import os
import logging
import argparse
from pathlib import Path
import uvloop
import asyncio
from typing import Optional

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.worker import run_worker
from arq.connections import RedisSettings, create_pool
from src.app.core.worker.settings import WorkerSettings, CONFIG
from src.app.core.config import settings
from src.app.core.worker.functions import (
    process_brief,
    serp_api_search,
    competitor_page_scrape,
)

def setup_logging(worker_id: str) -> None:
    """Configure logging with proper format and level."""
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_dir / f'worker_{worker_id}.log')
        ]
    )

def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Run ARQ worker with enhanced options')
    parser.add_argument(
        '--health-check',
        action='store_true',
        help='Check worker health and queue status'
    )
    parser.add_argument(
        '--burst',
        action='store_true',
        help='Run worker in burst mode - exit once all jobs are complete'
    )
    parser.add_argument(
        '--worker-id',
        default=os.environ.get('WORKER_ID', '1'),
        help='Worker ID for logging and monitoring (default: from WORKER_ID env var or "1")'
    )
    return parser.parse_args()

async def check_health() -> None:
    """Check worker health and queue status."""
    try:
        redis = await create_pool(RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None
        ))
        
        # Get worker health info
        health = await redis.get('arq:worker:health')
        if health:
            print("Worker is healthy ✅")
            print(f"Health info: {health.decode()}")
        else:
            print("No worker health info found ❌")
        
        # Get queue lengths
        queues = ['high', 'default', 'low']
        for queue in queues:
            length = await redis.llen(f'arq:queue:{queue}')
            print(f"Queue '{queue}' length: {length}")
        
        # Get job stats
        stats = {
            'completed': await redis.get('arq:job-stats:completed'),
            'failed': await redis.get('arq:job-stats:failed'),
            'retried': await redis.get('arq:job-stats:retried'),
            'ongoing': await redis.get('arq:job-stats:ongoing')
        }
        print("\nJob Statistics:")
        for key, value in stats.items():
            print(f"{key}: {value.decode() if value else 0}")
        
        await redis.aclose()
    except Exception as e:
        print(f"Error checking health: {e}")
        sys.exit(1)

def main() -> None:
    """Main entry point for the worker process."""
    args = parse_args()
    setup_logging(args.worker_id)
    logger = logging.getLogger(__name__)

    # Install uvloop for better performance
    uvloop.install()
    
    try:
        if args.health_check:
            asyncio.run(check_health())
            return

        logger.info(f"Starting worker {args.worker_id}...")
        if args.burst:
            logger.info("Burst mode enabled - worker will exit once queue is empty")
            
        # Use CONFIG from settings but override burst mode
        worker_config = CONFIG.copy()
        worker_config['burst'] = args.burst
        
        # Ensure Redis connection settings are correct
        redis_settings = RedisSettings(
            host=settings.REDIS_QUEUE_HOST,
            port=settings.REDIS_QUEUE_PORT,
            password=settings.REDIS_QUEUE_PASSWORD if hasattr(settings, 'REDIS_QUEUE_PASSWORD') else None
        )
        worker_config['redis_settings'] = redis_settings
        
        logger.info("Worker configuration:")
        logger.info(f"Redis: {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
        logger.info(f"Burst mode: {args.burst}")
        logger.info(f"Functions registered: {[f.__name__ for f in worker_config['functions']]}")
        
        asyncio.run(run_worker(**worker_config))
        
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt, shutting down...")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main() 