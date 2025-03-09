"""
Module: insights_tasks.py
Contains functions:
  - analyze_and_create_keyword_placements
Moved from keyword_placement.py.
"""

import asyncio
import logging
from datetime import datetime, UTC
from typing import List, Dict, Any, Tuple, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.app.core.db.database import get_db
from src.app.models.seo import (
    Brief, BriefKeyword, SnapshotHeading, PageSnapshot, 
    Placement, TrackedPage, Keyword
)
from src.app.services.ai_service import AIService
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts
from arq.connections import RedisSettings, create_pool
from src.app.core.config import settings
from src.app.core.worker.db import get_db_session
from openai import OpenAI, AsyncOpenAI

logger = logging.getLogger(__name__)

async def analyze_and_create_keyword_placements(ctx, brief_id, force=False, *args, **kwargs):
    # Original analyze_and_create_keyword_placements from keyword_placement.py (Line 308)
    logger.info(f"Starting keyword placement analysis for brief [brief_id={brief_id}, force={force}]")
    
    # Get job-specific timeouts
    job_timeout, http_timeout = get_job_timeouts('analyze_and_create_keyword_placements')
    logger.info(f"Using timeouts: job={job_timeout}s, http={http_timeout}s")
    
    # Get Redis connection from context
    redis = ctx.get('redis')
    if not redis:
        logger.error(f"Redis connection not found in context [brief_id={brief_id}]")
        return "Error: Redis connection not found"
    
    # Initialize progress tracker and get job ID
    progress = JobProgress(redis)
    job_id = ctx.get('job_id', get_deterministic_job_id("keyword_placement", brief_id))
    
    # Update initial progress
    await progress.update_progress(
        job_id=job_id,
        step="keyword_placement",
        status="in_progress",
        message="Starting keyword placement analysis",
        details={
            "progress": 0,
            "brief_id": brief_id,
            "errors": []
        }
    )
    
    try:
        # Get database session
        async with get_db_session() as db:
            # Check if placements already exist and skip if not forced
            result = await db.execute(
                select(Placement)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(TrackedPage.brief_id == brief_id)
            )
            existing_placements = result.scalars().all()
            
            if existing_placements and not force:
                logger.info(f"Placements already exist for brief {brief_id}, skipping (use force=True to override)")
                
                # Update progress
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="completed",
                    message="Placements already exist",
                    details={
                        "progress": 100,
                        "brief_id": brief_id,
                        "errors": []
                    }
                )
                
                return f"Placements already exist for brief {brief_id}"
            
            # If we're forcing recalculation with existing placements, delete them first
            if existing_placements and force:
                logger.info(f"Force recalculation requested - removing {len(existing_placements)} existing placements for brief {brief_id}")
                
                for placement in existing_placements:
                    await db.delete(placement)
                
                await db.commit()
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="in_progress",
                message="Getting keyword placement suggestions",
                details={
                    "progress": 25,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            # Get keyword placement suggestions with timeout
            try:
                suggestions_task = get_keyword_placements(brief_id, db)
                suggestions = await asyncio.wait_for(suggestions_task, timeout=http_timeout)
            except asyncio.TimeoutError:
                error_msg = f"Timeout getting keyword placement suggestions after {http_timeout} seconds"
                logger.error(error_msg)
                
                # Update progress with error
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="failed",
                    message=error_msg,
                    details={
                        "progress": 25,
                        "brief_id": brief_id,
                        "errors": [error_msg]
                    }
                )
                
                return error_msg
            
            if not suggestions:
                logger.warning(f"No keyword placement suggestions generated for brief {brief_id}")
                
                # Update progress
                await progress.update_progress(
                    job_id=job_id,
                    step="keyword_placement",
                    status="completed",
                    message="No suggestions generated",
                    details={
                        "progress": 100,
                        "brief_id": brief_id,
                        "errors": ["No keyword placement suggestions could be generated"]
                    }
                )
                
                return f"No keyword placement suggestions generated for brief {brief_id}"
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="in_progress",
                message="Creating placements from suggestions",
                details={
                    "progress": 75,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            # Create placements from suggestions
            placements_created = await create_placements_from_suggestions(brief_id, suggestions, db)
            
            # Update progress
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="completed",
                message=f"Created {placements_created} placements",
                details={
                    "progress": 100,
                    "brief_id": brief_id,
                    "errors": []
                }
            )
            
            logger.info(f"Successfully created {placements_created} placements for brief {brief_id}")
            return f"Successfully created {placements_created} placements for brief {brief_id}"
    
    except Exception as e:
        error_msg = f"Error analyzing keyword placements for brief {brief_id}: {str(e)}"
        logger.error(error_msg, exc_info=True)
        
        # Update progress with error
        try:
            await progress.update_progress(
                job_id=job_id,
                step="keyword_placement",
                status="failed",
                message=f"Failed to analyze keyword placements: {str(e)}",
                details={
                    "progress": 0,
                    "brief_id": brief_id,
                    "errors": [error_msg]
                }
            )
        except Exception as progress_error:
            logger.error(f"Failed to update progress: {str(progress_error)}")
        
        return error_msg 