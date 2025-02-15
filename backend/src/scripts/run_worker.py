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
from src.app.core.worker.settings import WorkerSettings
from src.app.core.config import settings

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

async def main():
    """Run the ARQ worker."""
    # Get worker ID from environment or default to 1
    worker_id = os.environ.get('WORKER_ID', '1')
    
    # Setup logging
    setup_logging(worker_id)
    logger = logging.getLogger(__name__)
    
    try:
        logger.info(f"Starting worker {worker_id}...")
        logger.info("Worker configuration:")
        logger.info(f"Redis: {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
        logger.info(f"Burst mode: {False}")
        logger.info(f"Functions registered: {[f.__name__ for f in WorkerSettings.functions]}")
        
        # Run the worker
        await run_worker(WorkerSettings)
        
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    uvloop.install()
    asyncio.run(main()) 