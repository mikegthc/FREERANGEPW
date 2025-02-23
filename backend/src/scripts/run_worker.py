#!/usr/bin/env python3
import sys
import os
from pathlib import Path
import argparse
import uvloop
import asyncio
from typing import Optional
from loguru import logger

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
    
    # Remove default handler
    logger.remove()
    
    # Add console handler with custom format
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>Worker {extra[worker_id]}</cyan> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level="INFO",
        colorize=True
    )
    
    # Add file handler with rotation
    logger.add(
        f"logs/worker_{worker_id}.log",
        rotation="1 day",
        retention="30 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | Worker {extra[worker_id]} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        compression="zip"
    )
    
    # Add worker_id to context
    logger.configure(extra={"worker_id": worker_id})

async def main():
    """Run the ARQ worker."""
    # Get worker ID from environment or default to 1
    worker_id = os.environ.get('WORKER_ID', '1')
    
    # Setup logging
    setup_logging(worker_id)
    
    try:
        logger.info("Starting worker...")
        logger.info("Worker configuration:")
        logger.info(f"Redis: {settings.REDIS_QUEUE_HOST}:{settings.REDIS_QUEUE_PORT}")
        logger.info(f"Burst mode: {False}")
        logger.info(f"Functions registered: {[f.__name__ for f in WorkerSettings.functions]}")
        
        # Run the worker
        await run_worker(WorkerSettings)
        
    except Exception as e:
        logger.exception(f"Fatal error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    uvloop.install()
    asyncio.run(main()) 