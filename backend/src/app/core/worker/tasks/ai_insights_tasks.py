"""
Worker tasks for orchestrating AI insights generation.
"""
from typing import Optional, List, Dict, Any
import asyncio
from loguru import logger
from sqlalchemy import select
from arq import Worker

from src.app.core.worker.db import get_db_session
from src.app.core.worker.task_chain import BriefTaskChain
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages
from src.app.models.seo import PerformanceMetrics
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage

async def process_tracked_page_insights(
    ctx: Worker,
    brief_id: int,
    redis: Any,
    task_chain: BriefTaskChain,
    queue_name: str,
    wait_timeout: int
) -> None:
    """
    Process AI insights for tracked pages associated with a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
        redis: Redis connection
        task_chain: Task chain for the brief
        queue_name: Queue name for ARQ jobs
        wait_timeout: Timeout for waiting on job results
    """
    await task_chain.set_current_task(redis, 'tracked_page_ai_insights')
    try:
        # Get tracked pages for the brief
        tracked_pages = await get_tracked_pages(brief_id)
        
        if tracked_pages:
            # Process each tracked page
            for tracked_page in tracked_pages:
                try:
                    # Generate a deterministic job ID
                    tracked_page_job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)
                    
                    # Enqueue job for tracked page insights
                    tracked_page_job = await redis.enqueue_job(
                        'generate_tracked_page_ai_insights',
                        tracked_page.id,
                        _queue_name=queue_name,
                        _job_id=tracked_page_job_id
                    )
                    
                    if tracked_page_job is not None:
                        try:
                            # Wait for the job to complete
                            tracked_page_result = await tracked_page_job.result(timeout=wait_timeout)
                            logger.info(f"Tracked page AI insights completed: {tracked_page_result}")
                        except asyncio.TimeoutError:
                            logger.warning(f"Timeout waiting for tracked page insights for page {tracked_page.id}")
                        except Exception as result_error:
                            logger.error(f"Error getting result for tracked page insights job: {str(result_error)}")
                except Exception as e:
                    error_msg = f"Tracked page AI insights failed for page {tracked_page.id}: {str(e)}"
                    logger.error(error_msg)
                    await task_chain.add_error(redis, 'tracked_page_ai_insights', error_msg)
            
            await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')
        else:
            logger.info(f"No tracked pages found for brief {brief_id}")
            await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')
    except Exception as e:
        error_msg = f"Tracked page AI insights failed: {str(e)}"
        logger.error(error_msg)
        await task_chain.add_error(redis, 'tracked_page_ai_insights', error_msg)
        # Continue with other tasks
        await task_chain.mark_task_complete(redis, 'tracked_page_ai_insights')

async def process_competitor_insights(
    ctx: Worker,
    brief_id: int,
    redis: Any,
    task_chain: BriefTaskChain,
    queue_name: str,
    wait_timeout: int
) -> None:
    """
    Process AI insights for competitors associated with a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
        redis: Redis connection
        task_chain: Task chain for the brief
        queue_name: Queue name for ARQ jobs
        wait_timeout: Timeout for waiting on job results
    """
    await task_chain.set_current_task(redis, 'competitor_ai_insights')
    try:
        # Query for brief competitors
        async with get_db_session() as db:
            stmt = select(BriefCompetitor).where(
                BriefCompetitor.brief_id == brief_id,
                BriefCompetitor.is_deleted == False
            )
            result = await db.execute(stmt)
            brief_competitors = result.scalars().all()
            
            if brief_competitors:
                # Process each competitor
                for brief_competitor in brief_competitors:
                    try:
                        # Generate a deterministic job ID
                        competitor_job_id = get_deterministic_job_id("competitor_insights", brief_competitor.id)
                        
                        # Enqueue job for competitor insights
                        competitor_job = await redis.enqueue_job(
                            'generate_competitor_insights',
                            brief_competitor.id,
                            _queue_name=queue_name,
                            _job_id=competitor_job_id
                        )
                        
                        if competitor_job is not None:
                            try:
                                # Wait for the job to complete
                                competitor_result = await competitor_job.result(timeout=wait_timeout)
                                logger.info(f"Competitor AI insights completed: {competitor_result}")
                            except asyncio.TimeoutError:
                                logger.warning(f"Timeout waiting for competitor insights for competitor {brief_competitor.id}")
                            except Exception as result_error:
                                logger.error(f"Error getting result for competitor insights job: {str(result_error)}")
                    except Exception as e:
                        error_msg = f"Competitor AI insights failed for competitor {brief_competitor.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'competitor_ai_insights', error_msg)
                
                await task_chain.mark_task_complete(redis, 'competitor_ai_insights')
            else:
                logger.info(f"No competitors found for brief {brief_id}")
                await task_chain.mark_task_complete(redis, 'competitor_ai_insights')
    except Exception as e:
        error_msg = f"Competitor AI insights failed: {str(e)}"
        logger.error(error_msg)
        await task_chain.add_error(redis, 'competitor_ai_insights', error_msg)
        # Continue with other tasks
        await task_chain.mark_task_complete(redis, 'competitor_ai_insights')

async def process_performance_metrics_insights(
    ctx: Worker,
    brief_id: int,
    redis: Any,
    task_chain: BriefTaskChain,
    queue_name: str,
    wait_timeout: int
) -> None:
    """
    Process AI insights for performance metrics associated with a brief.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
        redis: Redis connection
        task_chain: Task chain for the brief
        queue_name: Queue name for ARQ jobs
        wait_timeout: Timeout for waiting on job results
    """
    await task_chain.set_current_task(redis, 'performance_metrics_ai_insights')
    try:
        # First get tracked pages for this brief
        tracked_pages = await get_tracked_pages(brief_id)
        
        if not tracked_pages:
            logger.info(f"No tracked pages found for brief {brief_id}")
            await task_chain.mark_task_complete(redis, 'performance_metrics_ai_insights')
            return
            
        # Query for performance metrics for these tracked pages
        async with get_db_session() as db:
            tracked_page_ids = [tp.id for tp in tracked_pages]
            stmt = select(PerformanceMetrics).where(
                PerformanceMetrics.tracked_page_id.in_(tracked_page_ids),
                PerformanceMetrics.is_deleted == False if hasattr(PerformanceMetrics, 'is_deleted') else True
            )
            result = await db.execute(stmt)
            performance_metrics = result.scalars().all()
            
            if performance_metrics:
                # Process each metrics record
                for metrics in performance_metrics:
                    try:
                        # Generate a deterministic job ID
                        metrics_job_id = get_deterministic_job_id("metrics_insights", metrics.id)
                        
                        # Enqueue job for metrics insights
                        metrics_job = await redis.enqueue_job(
                            'generate_performance_metrics_insights',
                            metrics.id,
                            _queue_name=queue_name,
                            _job_id=metrics_job_id
                        )
                        
                        if metrics_job is not None:
                            try:
                                # Wait for the job to complete
                                metrics_result = await metrics_job.result(timeout=wait_timeout)
                                logger.info(f"Performance metrics AI insights completed: {metrics_result}")
                            except asyncio.TimeoutError:
                                logger.warning(f"Timeout waiting for performance metrics insights for metrics {metrics.id}")
                            except Exception as result_error:
                                logger.error(f"Error getting result for performance metrics insights job: {str(result_error)}")
                    except Exception as e:
                        error_msg = f"Performance metrics AI insights failed for metrics {metrics.id}: {str(e)}"
                        logger.error(error_msg)
                        await task_chain.add_error(redis, 'performance_metrics_ai_insights', error_msg)
                
                await task_chain.mark_task_complete(redis, 'performance_metrics_ai_insights')
            else:
                logger.info(f"No performance metrics found for brief {brief_id}")
                await task_chain.mark_task_complete(redis, 'performance_metrics_ai_insights')
    except Exception as e:
        error_msg = f"Performance metrics AI insights failed: {str(e)}"
        logger.error(error_msg)
        await task_chain.add_error(redis, 'performance_metrics_ai_insights', error_msg)
        # Continue with other tasks
        await task_chain.mark_task_complete(redis, 'performance_metrics_ai_insights')

async def process_all_ai_insights(
    ctx: Worker,
    brief_id: int,
    redis: Any,
    task_chain: BriefTaskChain,
    queue_name: str,
    wait_timeout: int
) -> None:
    """
    Process all AI insights for a brief in sequence.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief
        redis: Redis connection
        task_chain: Task chain for the brief
        queue_name: Queue name for ARQ jobs
        wait_timeout: Timeout for waiting on job results
    """
    # Process tracked page insights
    await process_tracked_page_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout)
    
    # Process competitor insights
    await process_competitor_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout)
    
    # Process performance metrics insights
    await process_performance_metrics_insights(ctx, brief_id, redis, task_chain, queue_name, wait_timeout) 