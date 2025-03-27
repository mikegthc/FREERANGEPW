"""
Optimized SEMrush data processing for the TaskGraph architecture.

This module provides functions for processing SEMrush data as part of the 
TaskGraph-based workflow, using circuit breakers and optimized database patterns.
"""

from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime, UTC
import asyncio
from loguru import logger

from arq.worker import Worker, Retry
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.models.seo import Brief, BriefKeyword, Keyword
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.services.semrush_service import SemrushService, SemrushKeywordDataRequest

# Constants
RETRY_DELAY = 5  # seconds
MAX_RETRIES = 3
BATCH_SIZE = 50  # Default batch size, can be overridden from settings

async def process_semrush_data(ctx: Worker, brief_id: int, force: bool = False, keyword_ids: Optional[List[int]] = None, **kwargs) -> Dict[str, Any]:
    """
    Process SEMrush keyword data for a brief.
    
    This function works directly with the ARQ worker context, suitable for 
    being called via the ARQ job system.
    
    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to process
        force: If True, will reprocess keywords even if they already have data
        keyword_ids: Optional list of specific keyword IDs to process
        **kwargs: Additional parameters passed by ARQ, including _ctx
        
    Returns:
        Dict[str, Any]: Results of the processing
    """
    logger.info(f"Processing SEMrush data for brief {brief_id} with force={force}")
    
    # Get resources from context
    redis = ctx.get('redis')
    
    # Can also get service from context if available
    semrush_service = ctx.get('semrush_service')
    if not semrush_service:
        # Create new service if not provided
        semrush_service = SemrushService(
            api_key=settings.SEMRUSH_API_KEY,
            mock=getattr(settings, 'MOCK_SERVICES', False)
        )
    
    # Define task key for status updates
    task_key = f"task:brief_{brief_id}:semrush_data"
    
    # Initialize task status
    if redis:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=0,
            task_name="semrush_data"
        )
    
    try:
        # Step 1: Get keywords to process
        keywords_to_process, brief = await get_keywords_to_process(brief_id, force, keyword_ids)
        
        # Update progress
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=10,
                task_name="semrush_data",
                metadata={"keyword_count": len(keywords_to_process)}
            )
        
        # Early return if no keywords to process
        if not keywords_to_process:
            logger.info(f"No keywords to process for brief {brief_id}")
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="semrush_data",
                    metadata={"skipped": True, "reason": "No keywords to process"}
                )
            return {"status": "success", "message": "No keywords to process"}
        
        # Step 2: Process keywords in batches
        result = await process_keyword_batches(keywords_to_process, brief, semrush_service, redis, task_key)
        
        # Step 3: Update brief metadata with completion information
        await update_brief_metadata(brief_id, result)
        
        # Return the result
        return result
        
    except Exception as e:
        error_msg = f"Error processing SEMrush data: {str(e)}"
        logger.error(error_msg)
        
        # Special handling for rate limits and other retryable errors
        error_str = str(e).lower()
        if any(term in error_str for term in ['rate limit', 'quota', 'timeout']):
            logger.warning(f"Retryable error encountered: {error_str}")
            # Use Retry from ARQ to properly handle retries 
            raise Retry(RETRY_DELAY)
        
        # Update task status for non-retryable errors
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                progress=0,
                task_name="semrush_data",
                metadata={"error": error_msg}
            )
        
        # Return error information
        return {
            "status": "error",
            "message": error_msg,
            "error": str(e)
        }

async def get_keywords_to_process(brief_id: int, force: bool, keyword_ids: Optional[List[int]] = None) -> Tuple[List[Tuple[BriefKeyword, str]], Optional[Brief]]:
    """
    Get the keywords that need to be processed.
    
    Args:
        brief_id: ID of the brief
        force: Whether to process all keywords even if they have data
        keyword_ids: Optional list of specific keyword IDs to process
        
    Returns:
        Tuple containing:
        - List of tuples with (BriefKeyword, keyword_text)
        - Brief object
    """
    keywords_to_process = []
    brief = None
    
    async with optimized_transaction_pattern() as session:
        # Query data with a short transaction
        async with session.begin():
            from sqlalchemy import select, and_
            
            # Get the brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            # Query for keywords
            if keyword_ids:
                # If specific keyword IDs provided, use those
                stmt = select(BriefKeyword, Keyword).join(
                    Keyword, BriefKeyword.keyword_id == Keyword.id
                ).where(
                    and_(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.is_deleted == False,
                        BriefKeyword.keyword_id.in_(keyword_ids)
                    )
                )
            else:
                # Otherwise, get all keywords for the brief
                stmt = select(BriefKeyword, Keyword).join(
                    Keyword, BriefKeyword.keyword_id == Keyword.id
                ).where(
                    and_(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.is_deleted == False
                    )
                )
            
            result = await session.execute(stmt)
            
            # Filter keywords based on force parameter
            for brief_keyword, keyword in result:
                # Skip if we already have data and not forcing
                if not force and brief_keyword.semrush_data:
                    continue
                
                # Skip if keyword text is empty
                if not keyword.keyword_text or keyword.keyword_text.strip() == "":
                    continue
                
                keywords_to_process.append((brief_keyword, keyword.keyword_text))
    
    return keywords_to_process, brief

async def process_keyword_batches(
    keywords_to_process: List[Tuple[BriefKeyword, str]],
    brief: Brief,
    semrush_service: SemrushService,
    redis: Optional[Redis] = None,
    task_key: Optional[str] = None
) -> Dict[str, Any]:
    """
    Process keywords in batches.
    
    Args:
        keywords_to_process: List of tuples with (BriefKeyword, keyword_text)
        brief: Brief object
        semrush_service: SemrushService to use for API calls
        redis: Optional Redis client for status updates
        task_key: Optional task key for status updates
        
    Returns:
        Dict with processing results
    """
    # Get batch size from settings or use default
    batch_size = getattr(settings, 'SEMRUSH_DATA_BATCH_SIZE', BATCH_SIZE)
    
    # Initialize counters
    total_keywords = len(keywords_to_process)
    successful = 0
    failed = 0
    
    # Prepare batches
    batches = []
    current_batch = []
    batch_mapping = {}  # Maps keyword text to brief_keyword for each batch
    
    for i, (brief_keyword, keyword_text) in enumerate(keywords_to_process):
        current_batch.append(keyword_text)
        if keyword_text not in batch_mapping:
            batch_mapping[keyword_text] = []
        # Store the IDs, not the objects themselves
        batch_mapping[keyword_text].append({
            "brief_keyword_id": brief_keyword.id,
            "keyword_id": brief_keyword.keyword_id
        })
        
        # When batch is full or this is the last item, add to batches
        if len(current_batch) >= batch_size or i == total_keywords - 1:
            batches.append({
                "keywords": current_batch.copy(),
                "mapping": batch_mapping.copy()
            })
            current_batch = []
            batch_mapping = {}
    
    # Update progress
    if redis and task_key:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="semrush_data",
            metadata={"batches": len(batches)}
        )
    
    # Process each batch
    async with optimized_transaction_pattern() as session:
        for batch_index, batch in enumerate(batches):
            try:
                # Update progress
                if redis and task_key:
                    progress = 20 + int((batch_index / len(batches)) * 60)  # Progress from 20-80%
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=progress,
                        task_name="semrush_data",
                        metadata={"batch": f"{batch_index+1}/{len(batches)}"}
                    )
                
                # Create request for this batch
                request = SemrushKeywordDataRequest(
                    keywords=batch["keywords"],
                    database=brief.country.value.lower() if hasattr(brief, 'country') and brief.country else "us"
                )
                
                # Make API call - this uses circuit breaker internally in SemrushService
                logger.info(f"Calling SEMrush API for batch {batch_index+1}/{len(batches)} ({len(batch['keywords'])} keywords)")
                response = await semrush_service.get_keyword_data(request)
                
                if response.error:
                    logger.error(f"SEMrush API error: {response.error}")
                    failed += len(batch["keywords"])
                    continue
                
                if not response.data:
                    logger.warning(f"No data returned from SEMrush for batch {batch_index+1}")
                    failed += len(batch["keywords"])
                    continue
                
                # Process the API response
                batch_successful, batch_failed = await process_batch_results(
                    session=session,
                    batch=batch,
                    response_data=response.data
                )
                
                successful += batch_successful
                failed += batch_failed
                
                # Short delay between batches to avoid rate limits
                if batch_index < len(batches) - 1:
                    await asyncio.sleep(1)
                
            except Exception as e:
                logger.error(f"Error processing batch {batch_index+1}: {str(e)}")
                failed += len(batch["keywords"])
                
                # Check for rate limit or quota errors to trigger retry
                error_str = str(e).lower()
                if any(term in error_str for term in ['rate limit', 'quota', 'timeout']):
                    logger.warning(f"Retryable error in batch {batch_index+1}: {error_str}")
                    raise Retry(RETRY_DELAY)
    
    # Final update to progress
    if redis and task_key:
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="semrush_data",
            metadata={
                "total": total_keywords,
                "successful": successful,
                "failed": failed
            }
        )
    
    # Return results
    return {
        "status": "success" if failed == 0 else "partial",
        "total": total_keywords,
        "successful": successful,
        "failed": failed,
        "message": f"Processed {successful}/{total_keywords} keywords successfully"
    }

async def process_batch_results(
    session: AsyncSession,
    batch: Dict[str, Any],
    response_data: List[Dict[str, Any]]
) -> Tuple[int, int]:
    """
    Process a batch of SEMrush API results and update the database.
    
    Args:
        session: Database session
        batch: Batch information with keyword mappings
        response_data: Response data from SEMrush API
        
    Returns:
        Tuple of (successful_count, failed_count)
    """
    successful = 0
    failed = 0
    
    # Map response data by keyword
    keyword_data_map = {}
    for item in response_data:
        keyword = item.get("keyword", "").lower().strip()
        if keyword:
            # Handle volume conversion
            volume = item.get("volume", 0)
            if isinstance(volume, str):
                if volume == "0-10":
                    volume = 5  # Use average for range
                else:
                    try:
                        volume = int(volume.replace(",", ""))
                    except (ValueError, AttributeError):
                        volume = 0
            elif isinstance(volume, (int, float)):
                volume = int(volume)
            else:
                volume = 0
            
            # Handle KD conversion
            kd = item.get("kd", 0)
            if isinstance(kd, str):
                try:
                    kd = int(kd.replace("%", ""))
                except (ValueError, AttributeError):
                    kd = 0
            elif isinstance(kd, (int, float)):
                kd = int(kd)
            else:
                kd = 0
            
            # Store processed data
            keyword_data_map[keyword] = {
                "volume": volume,
                "kd": kd,
                "intents": item.get("intents", "")
            }
    
    # Update BriefKeywords with SEMrush data in a transaction
    from sqlalchemy import select
    from sqlalchemy.exc import NoResultFound

    async with session.begin():
        for keyword_text, brief_keyword_data_list in batch["mapping"].items():
            keyword_lower = keyword_text.lower().strip()
            data = keyword_data_map.get(keyword_lower)
            
            if data:
                for brief_keyword_data in brief_keyword_data_list:
                    try:
                        # Get the brief keyword from the database using its ID
                        brief_keyword_id = brief_keyword_data["brief_keyword_id"]
                        keyword_id = brief_keyword_data["keyword_id"]
                        
                        # Query for BriefKeyword within this session
                        stmt = select(BriefKeyword).where(BriefKeyword.id == brief_keyword_id)
                        result = await session.execute(stmt)
                        brief_keyword = result.scalar_one()
                        
                        # Update BriefKeyword fields
                        brief_keyword.volume = data["volume"]
                        brief_keyword.kd = data["kd"]
                        
                        # Store all data in semrush_data JSON field too
                        brief_keyword.semrush_data = {
                            "volume": data["volume"],
                            "kd": data["kd"],
                            "intents": data["intents"],
                            "updated_at": datetime.now(UTC).isoformat()
                        }
                        
                        # Also update the Keyword record
                        try:
                            # Query for Keyword within this session
                            stmt = select(Keyword).where(Keyword.id == keyword_id)
                            result = await session.execute(stmt)
                            keyword = result.scalar_one()
                            
                            keyword.volume = data["volume"]
                            keyword.kd = data["kd"]
                        except Exception as keyword_err:
                            logger.error(f"Error updating Keyword record {keyword_id}: {str(keyword_err)}")
                        
                        successful += 1
                    except NoResultFound:
                        logger.error(f"BriefKeyword with ID {brief_keyword_id} not found")
                        failed += 1
                    except Exception as e:
                        logger.error(f"Error updating BriefKeyword with ID {brief_keyword_id}: {str(e)}")
                        failed += 1
            else:
                # Mark as processed even if no data returned
                for brief_keyword_data in brief_keyword_data_list:
                    try:
                        # Get the brief keyword from the database using its ID
                        brief_keyword_id = brief_keyword_data["brief_keyword_id"]
                        
                        # Query for BriefKeyword within this session
                        stmt = select(BriefKeyword).where(BriefKeyword.id == brief_keyword_id)
                        result = await session.execute(stmt)
                        brief_keyword = result.scalar_one()
                        
                        brief_keyword.volume = 0
                        brief_keyword.kd = 0
                        brief_keyword.semrush_data = {
                            "volume": 0,
                            "kd": 0,
                            "intents": "",
                            "updated_at": datetime.now(UTC).isoformat(),
                            "no_data": True
                        }
                        failed += 1
                    except NoResultFound:
                        logger.error(f"BriefKeyword with ID {brief_keyword_id} not found")
                        failed += 1
                    except Exception as e:
                        logger.error(f"Error updating BriefKeyword with ID {brief_keyword_id}: {str(e)}")
                        failed += 1
    
    return successful, failed

async def update_brief_metadata(brief_id: int, result: Dict[str, Any]) -> None:
    """
    Update brief metadata with SEMrush data processing results.
    
    Args:
        brief_id: ID of the brief
        result: Processing results
    """
    async with optimized_transaction_pattern() as session:
        # Query brief in a short transaction
        async with session.begin():
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.error(f"Brief {brief_id} not found when updating metadata")
                return
        
        # Update metadata
        metadata = brief.brief_metadata or {}
        if isinstance(metadata, str):
            import json
            try:
                metadata = json.loads(metadata)
            except json.JSONDecodeError:
                metadata = {}
        
        # Add SEMrush data completion information
        metadata = {
            **metadata,
            "semrush_data_completed_at": datetime.now(UTC).isoformat(),
            "semrush_data_stats": {
                "total_keywords": result.get("total", 0),
                "successful": result.get("successful", 0),
                "failed": result.get("failed", 0),
                "status": result.get("status", "unknown")
            }
        }
        
        # Update brief in a new transaction
        async with session.begin():
            brief = await session.get(Brief, brief_id)
            if brief:
                brief.brief_metadata = metadata 

async def process_semrush_data_for_graph(redis: Redis, brief_id: int, force: bool = False, **kwargs) -> Dict[str, Any]:
    """
    Process SEMrush keyword data for a brief as part of a TaskGraph.
    
    This function is meant to be called directly from the TaskGraph architecture
    and handles all interactions with the SEMrush API and database updates.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        force: Whether to force reprocessing even if data already exists
        **kwargs: Additional parameters passed by the TaskGraph system
        
    Returns:
        Dict[str, Any]: Processing results
    """
    logger.info(f"Processing SEMrush data for brief {brief_id} with TaskGraph, force={force}")
    
    # Define the task key for status tracking
    task_key = f"task:brief_{brief_id}:semrush_data"
    
    # Initialize task status
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name="semrush_data"
    )
    
    try:
        # Get SemrushService
        semrush_service = SemrushService(
            api_key=settings.SEMRUSH_API_KEY,
            mock=getattr(settings, 'MOCK_SERVICES', False)
        )
        
        # Step 1: Get keywords to process
        keywords_to_process, brief = await get_keywords_to_process(brief_id, force)
        
        # Update progress
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="semrush_data",
            metadata={"keyword_count": len(keywords_to_process)}
        )
        
        # Early return if no keywords to process
        if not keywords_to_process:
            logger.info(f"No keywords to process for brief {brief_id}")
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="semrush_data",
                metadata={"skipped": True, "reason": "No keywords to process"}
            )
            return {"status": "success", "message": "No keywords to process"}
        
        # Step 2: Process keywords in batches
        result = await process_keyword_batches(keywords_to_process, brief, semrush_service, redis, task_key)
        
        # Step 3: Update brief metadata with completion information
        await update_brief_metadata(brief_id, result)
        
        logger.info(f"SEMrush data processing completed for brief {brief_id}: {result}")
        return result
        
    except Exception as e:
        error_msg = f"Error processing SEMrush data: {str(e)}"
        logger.error(error_msg)
        
        # Update task status
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name="semrush_data",
            metadata={"error": error_msg}
        )
        
        # Check for rate limits and other retryable errors
        error_str = str(e).lower()
        if any(term in error_str for term in ['rate limit', 'quota', 'timeout']):
            logger.warning(f"Retryable error encountered in TaskGraph: {error_str}")
            # For TaskGraph, we return error info instead of raising Retry
            return {
                "status": "error",
                "message": error_msg,
                "error": str(e),
                "retryable": True
            }
        
        # Return error result
        return {
            "status": "error",
            "message": error_msg,
            "error": str(e)
        } 