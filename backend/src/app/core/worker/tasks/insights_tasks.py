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
from redis.asyncio import Redis
from pydantic import BaseModel, Field
from src.app.core.db.database import get_db
from src.app.models.seo import (
    Brief, BriefKeyword, SnapshotHeading, PageSnapshot, 
    Placement, TrackedPage, Keyword, PerformanceMetrics
)
from src.app.models.serp import BriefCompetitor
from src.app.services.ai_service import AIService
from src.app.core.worker.progress import JobProgress
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, wait_for_job_with_timeout, get_task_status_safely
from src.app.core.worker.db import get_db_session
from src.app.core.worker.constants import HTTP_TIMEOUT, JOB_TIMEOUT, queue_name, WAIT_TIMEOUT
from openai import AsyncOpenAI
from src.app.core.config import settings
from arq.connections import RedisSettings, create_pool
from loguru import logger
from src.app.core.utils.db_optimization import optimized_transaction_pattern, TaskGraph
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.redis_helpers import update_task_status
import json

# Import task helper functions for standardized progress tracking
from src.app.core.utils.task_helpers import (
    execute_task_with_progress,
    execute_arq_job_with_progress,
    execute_batch_tasks_with_progress,
    update_brief_metadata
)

class KeywordPlacementAnalyzer:
    """
    Analyzes and suggests keyword placements for headings in a page.
    Uses OpenAI's AI capabilities with proper circuit breaker and timeout handling.
    """
    
    def __init__(self, worker_ctx=None):
        """
        Initialize the analyzer with OpenAI service and circuit breakers.
        
        Args:
            worker_ctx: Optional worker context for resource sharing
        """
        # Use AIService from context if available
        if worker_ctx and 'ai_service' in worker_ctx:
            self.ai_service = worker_ctx['ai_service']
        else:
            self.ai_service = AIService()
            
        # Database circuit breaker for database operations
        self.db_circuit = CircuitBreaker(
            name="db-keyword-placement",
            failure_threshold=5,
            recovery_timeout=30,
            timeout=30
        )
        
    async def analyze_keyword_placements(
        self, 
        keywords: List[Tuple[str, int]], 
        headings: List[Tuple[str, int]],
        timeout: float = HTTP_TIMEOUT
    ) -> List[Dict[str, Any]]:
        """
        Analyze keyword placements in headlines using AI with proper timeouts and circuit breaker.
        
        Args:
            keywords: List of tuples (keyword_text, keyword_id)
            headings: List of tuples (heading_text, heading_id)
            timeout: API call timeout in seconds (defaults to HTTP_TIMEOUT)
            
        Returns:
            List of keyword placement suggestions
        """
        # Validate inputs
        if not keywords:
            logger.warning("No keywords provided for placement analysis")
            return []
            
        if not headings:
            logger.warning("No headings provided for placement analysis")
            return []
            
        # Construct the OpenAI prompt
        prompt = self._build_analysis_prompt(keywords, headings)
        logger.debug(f"Analyzing {len(keywords)} keywords for {len(headings)} headings")
         
        try:
            # Verify we have a valid client before making the call
            if self.ai_service.client is None:
                raise ValueError("OpenAI client is not initialized. Check if OPENAI_API_KEY is set.")
            
            # Log before making API call
            logger.info(f"Making OpenAI API call for keyword placement analysis with timeout of {timeout}s")
            
            # Use the API with higher token limits
            try:
                # First try using the API with higher token limits
                logger.info("Using OpenAI API with 10k token limit")
                response = await self.ai_service.create_response(
                    system_prompt=prompt,
                    model=settings.OPENAI_MODEL,
                    temperature=0.8,
                    max_output_tokens=10000,  # Set to 10k tokens for large outputs
                    use_extraction_circuit=True,
                )
                
                # Extract content from the API format - standard format used by chat.completions
                content = response.choices[0].message.content
                logger.info("OpenAI API call with high token limit completed successfully")
            except Exception as e:
                # Fall back to the regular chat completion API if Responses API fails
                logger.warning(f"Extended token API failed: {str(e)}. Falling back to standard chat completion.")
                response = await self.ai_service.create_chat_completion(
                    messages=[{"role": "user", "content": prompt}],
                    model=settings.OPENAI_MODEL,
                    temperature=0.8,
                    use_extraction_circuit=True,
                    max_tokens=4096,  # Use the maximum allowed for chat completion
                )
                content = response.choices[0].message.content
                logger.info("OpenAI API call completed successfully using fallback method")
            
            # Clean up the content by removing markdown code blocks if present
            content = self._clean_response_content(content)
            
            # Parse the response directly without circuit breaker since it's a synchronous operation
            return self._parse_ai_response(content)
            
        except asyncio.TimeoutError:
            logger.error(f"OpenAI API call timed out after {timeout}s")
            raise TimeoutError(f"OpenAI API timeout after {timeout} seconds")
        except Exception as e:
            error_type = type(e).__name__
            logger.error(f"Error in keyword placement analysis: {error_type}: {str(e)}")
            
            if "Circuit" in error_type or "Circuit" in str(e):
                raise RuntimeError(f"OpenAI service unavailable: {str(e)}")
                
            if "Rate" in error_type or "rate limit" in str(e).lower():
                logger.warning("Rate limit exceeded for OpenAI API")
                raise RuntimeError(f"OpenAI rate limit exceeded. Please try again in a few minutes.")
                
            # Generic error fallback
            raise RuntimeError(f"Failed to analyze keyword placements: {str(e)}")
    
    def _build_analysis_prompt(self, keywords: List[Tuple[str, int]], headings: List[Tuple[str, int]]) -> str:
        """
        Build the prompt for OpenAI API based on keywords and headings.
        
        Args:
            keywords: List of tuples (keyword_text, keyword_id)
            headings: List of tuples (heading_text, heading_id)
            
        Returns:
            Prompt string for OpenAI API
        """
        return f"""You are an experienced SEO manager. 
        You are mapping researched SEO keywords to webpage headlines for Allianz brand and products. 
        You are given a list of headlines and their ids in tuple format, as well as a list of keywords and their ids in tuple format. Headlines are sorted by their order of occurrence within the webpage, and they are labeled by their level h1-h6. Keywords are sorted based on their value for the SEO manager.

For each headline, distribute keywords based on:
- Topic focus and subject matter
- the Consumer journey stage it addresses
- Content hierarchy importance (H1/H2/H3)

STEP 1: MAPPING ALGORITHM
Apply these rules in sequence:
1. Prioritize higher-value keywords for higher level headlines.
2. Assign informational keywords to question-based headlines.
3. Match coverage keywords to benefit-focused headlines.
4. Ensure even distribution of high-value terms across major sections.
5. Limit any single headline with level lower than h2 (h3, h4, ...) to max 3 keyword suggestions.
6. Do not place keywords to the headlines that are not related to the main subject of the page, e.g. opening hours, cookie- and GDPR-related headers. You still need to include the "headline_id;" for these, but nothing after.

STEP 2: OUTPUT FORMAT
headline_id; keyword_id1, keyword_id2, keyword_id3, ...

IMPORTANT:
- Only output the list of keyword IDs, no other text or comments.
- Make sure the suggestions are lists of keyword IDs, not a list of keyword texts.
- Do not apply any markdown nor html formatting or tags. Just plain text according to the given format.
- re-using same keywords for different headlines is allowed if they are distributed logically. Aim for less repetitions and more specific focus.
- make sure every headline has at least 1 suggestion, if none (e.g. for ignore headings), still include the "headline_id;" but nothing after
- Do not leave out any given headlines. The input and output counts should match.
- No code tags, e.g.```, or ```python or ```json tags. Just plain text.

---------------------
HEADLINES: {headings}
KEYWORDS: {keywords}
        """
    
    def _clean_response_content(self, content: str) -> str:
        """
        Clean up the response content by removing markdown code blocks.
        
        Args:
            content: Raw response content
            
        Returns:
            Cleaned content
        """
        # Remove markdown code block indicators
        lines = content.split('\n')
        cleaned_lines = []
        skip_current_line = False
        
        for line in lines:
            # Skip if this line contains only the code block marker
            if line.strip() == '```':
                skip_current_line = True
                continue
            
            # Skip if this line starts a language-specific block
            if line.strip().startswith('```') and len(line.strip()) > 3:
                skip_current_line = True
                continue
                
            if not skip_current_line:
                cleaned_lines.append(line)
            else:
                skip_current_line = False
        
        return '\n'.join(cleaned_lines)
    
    def _parse_ai_response(self, content: str) -> List[Dict[str, Any]]:
        """
        Parse the AI response into structured keyword placement suggestions.
        
        Args:
            content: Raw AI response text
            
        Returns:
            List of structured suggestions with headline_id and suggestions list
        """
        if not content or not content.strip():
            logger.warning("Empty content received from AI response")
            return []
            
        recommendations = content.split("\n")
        result = []
        
        # Track statistics for logging
        total_lines = len(recommendations)
        processed_lines = 0
        skipped_lines = 0
        
        for rec in recommendations:
            processed_lines += 1
            
            # Skip empty lines and markdown code block markers
            if not rec.strip() or rec.strip() == "```":
                skipped_lines += 1
                continue
                
            if ";" in rec:
                parts = rec.split(";")
                headline_id_str = parts[0].strip()
                
                # Convert headline_id to integer
                try:
                    headline_id = int(headline_id_str)
                except ValueError:
                    logger.warning(f"Invalid headline ID: {headline_id_str}, skipping")
                    skipped_lines += 1
                    continue
                
                # Process suggestions
                suggestions = []
                if len(parts) > 1 and parts[1].strip():
                    for kw_id_str in parts[1].split(","):
                        kw_id_str = kw_id_str.strip()
                        if kw_id_str:
                            try:
                                kw_id = int(kw_id_str)
                                suggestions.append(kw_id)
                            except ValueError:
                                logger.warning(f"Invalid keyword ID: {kw_id_str}, skipping")
                
                # Add the parsed suggestion
                result.append({
                    "headline_id": headline_id,
                    "suggestions": suggestions
                })
            else:
                # Line doesn't match expected format
                skipped_lines += 1
                logger.warning(f"Unexpected format in line #{processed_lines}: {rec}")
        
        # Log summary of parsing results
        valid_lines = processed_lines - skipped_lines
        logger.info(f"Parsed {valid_lines} valid suggestions from {total_lines} lines, skipped {skipped_lines} lines")
        
        return result

# Define our own KeywordPlacementRequest class since it's not in the AI service
class KeywordPlacementRequest(BaseModel):
    """Request model for keyword placement suggestions."""
    keywords: List[Dict[str, Any]] = Field(..., description="List of keywords with id, text, and score")
    headings: List[Dict[str, Any]] = Field(..., description="List of headings with id, level, text, and position")
    focus_keyword: str = Field(..., description="The focus keyword for the page")
    content: str = Field(..., description="The page content")
    language: str = Field(..., description="The language code")

async def fetch_keyword_and_heading_data(brief_id: int) -> Tuple[List[Tuple[str, int]], List[Tuple[str, int]], Optional[int]]:
    """
    Fetch keyword and heading data for a brief with optimized transaction handling.
    
    Args:
        brief_id: ID of the brief
        
    Returns:
        Tuple containing:
        - List of keyword tuples (keyword_text, keyword_id)
        - List of heading tuples (heading_text, heading_id)
        - ID of the tracked page (or None if not found)
    """
    keyword_data = []
    heading_data = []
    tracked_page_id = None
    
    async with optimized_transaction_pattern() as db:
        # Step 1: Get brief keywords
        async with db.begin():
            result = await db.execute(
                select(BriefKeyword)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.suggested == True,
                    BriefKeyword.is_deleted == False
                )
                .join(Keyword)
                .order_by(Keyword.volume.desc().nullslast())
            )
            brief_keywords = result.scalars().all()
            
            # Get tracked pages
            result = await db.execute(
                select(TrackedPage)
                .where(
                    TrackedPage.brief_id == brief_id,
                    TrackedPage.is_deleted == False
                )
            )
            tracked_pages = result.scalars().all()
            
            # If no keywords or tracked pages, return early
            if not brief_keywords or not tracked_pages:
                return [], [], None
            
            tracked_page_id = tracked_pages[0].id
            
            # Get the latest snapshot
            result = await db.execute(
                select(PageSnapshot)
                .where(PageSnapshot.tracked_page_id == tracked_page_id)
                .order_by(PageSnapshot.scraped_at.desc())
                .limit(1)
            )
            snapshot = result.scalar_one_or_none()
            
            # If no snapshot, return early
            if not snapshot:
                return [], [], tracked_page_id
            
            # Get headings
            result = await db.execute(
                select(SnapshotHeading)
                .where(SnapshotHeading.snapshot_id == snapshot.id)
                .order_by(SnapshotHeading.position)
            )
            headings = result.scalars().all()
            
            # If no headings, return early
            if not headings:
                return [], [], tracked_page_id
        
        # Step 2: Process results without holding locks
        # Prepare keyword data
        for kw in brief_keywords:
            keyword = await kw.awaitable_attrs.keyword
            keyword_data.append((keyword.keyword_text, kw.id))
        
        # Prepare heading data
        for heading in headings:
            heading_data.append((f"h{heading.level}:{heading.text}", heading.id))
    
    return keyword_data, heading_data, tracked_page_id

async def get_keyword_suggestions(brief_id: int, ctx_or_redis=None) -> List[Dict[str, Any]]:
    """
    Get keyword placement suggestions for a brief.
    
    Args:
        brief_id: ID of the brief
        ctx_or_redis: Optional worker context or Redis client
        
    Returns:
        List of keyword placement suggestions
    """
    logger.info(f"Getting keyword placement suggestions for brief {brief_id}")
    
    # Extract worker context if available
    worker_ctx = None
    if isinstance(ctx_or_redis, dict):
        worker_ctx = ctx_or_redis
    
    # Use our helper function to get keyword and heading data
    keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(brief_id)
    
    if not keyword_data:
        logger.warning(f"No keywords found for brief {brief_id}")
        return []
    
    if not heading_data:
        logger.warning(f"No headings found for brief {brief_id}")
        return []
    
    # Get AI suggestions using the AIService
    analyzer = KeywordPlacementAnalyzer(worker_ctx)
    try:
        suggestions = await analyzer.analyze_keyword_placements(keyword_data, heading_data)
        
        if not suggestions:
            logger.warning(f"No keyword placement suggestions generated for brief {brief_id}")
            return []
        
        return suggestions
    except Exception as e:
        logger.error(f"Error getting keyword placement suggestions: {str(e)}")
        # Return empty list on error, the parent function will handle this case
        return []

async def create_placements(brief_id: int, suggestions: Optional[List[Dict[str, Any]]] = None) -> int:
    """
    Create placement records from AI suggestions.
    
    Args:
        brief_id: ID of the brief
        suggestions: List of keyword placement suggestions (if None, will be fetched)
        
    Returns:
        Number of placements created
    """
    logger.info(f"Creating placements for brief {brief_id}")
    
    # Set up circuit breakers
    db_circuit = CircuitBreaker("db-placements-create")
    
    # If suggestions were not passed, fetch them
    if suggestions is None:
        try:
            logger.info(f"No suggestions provided to create_placements, fetching them for brief {brief_id}")
            suggestions = await get_keyword_suggestions(brief_id)
        except Exception as e:
            logger.error(f"Error fetching keyword suggestions: {str(e)}")
            return 0
    
    if not suggestions:
        logger.warning(f"No suggestions available for creating placements for brief {brief_id}")
        return 0
    
    # Create placements with circuit breaker protection
    try:
        return await db_circuit.execute(_create_placements_internal, brief_id, suggestions)
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error creating placements: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when creating placements")
            return 0
            
        return 0

async def _create_placements_internal(brief_id: int, suggestions: List[Dict[str, Any]]) -> int:
    """
    Internal function to create placement records with optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        suggestions: List of keyword placement suggestions
        
    Returns:
        Number of placements created
    """
    placements_created = 0
    
    async with optimized_transaction_pattern() as db:
        # Step 1: Get tracked pages with a single transaction
        async with db.begin():
            result = await db.execute(
                select(TrackedPage)
                .where(
                    TrackedPage.brief_id == brief_id,
                    TrackedPage.is_deleted == False
                )
            )
            tracked_pages = result.scalars().all()
            
            if not tracked_pages:
                logger.warning(f"No tracked pages found for brief {brief_id}")
                return 0
                
            tracked_page = tracked_pages[0]
            
            # Pre-fetch all headings and brief keywords to optimize
            heading_ids = [suggestion["headline_id"] for suggestion in suggestions]
            headings = {}
            
            if heading_ids:
                heading_result = await db.execute(
                    select(SnapshotHeading)
                    .where(SnapshotHeading.id.in_(heading_ids))
                )
                headings = {h.id: h for h in heading_result.scalars().all()}
            
            # Get all unique keyword IDs
            keyword_ids = set()
            for suggestion in suggestions:
                keyword_ids.update(suggestion["suggestions"])
            
            brief_keywords = {}
            if keyword_ids:
                keyword_result = await db.execute(
                    select(BriefKeyword)
                    .where(BriefKeyword.id.in_(keyword_ids))
                )
                brief_keywords = {kw.id: kw for kw in keyword_result.scalars().all()}
        
        # Step 2: Prepare placement records (without holding transaction)
        now = datetime.now(UTC)
        placements_to_create = []
        
        for suggestion in suggestions:
            heading_id = suggestion["headline_id"]
            heading = headings.get(heading_id)
            
            if not heading:
                logger.warning(f"Heading {heading_id} not found, skipping")
                continue
            
            # Process each keyword suggestion for this heading
            for position, keyword_id in enumerate(suggestion["suggestions"]):
                brief_keyword = brief_keywords.get(keyword_id)
                
                if not brief_keyword:
                    logger.warning(f"Brief keyword {keyword_id} not found, skipping")
                    continue
                
                # Create the placement object
                placements_to_create.append({
                    "brief_keyword_id": brief_keyword.id,
                    "snapshot_heading_id": heading.id,
                    "manual": False,  # AI-suggested
                    "tracked_page_id": tracked_page.id,
                    "keyword_id": brief_keyword.keyword_id,
                    "position": position,
                    "date": now,
                    "created_at": now,
                    "updated_at": now
                })
        
        # Step 3: Batch create placements in a new transaction
        if placements_to_create:
            async with db.begin():
                try:
                    # Use a more efficient bulk insert approach
                    from sqlalchemy.dialects.postgresql import insert
                    from src.app.models.seo import Placement
                    
                    # Process in batches to avoid PostgreSQL limitations
                    batch_size = 100
                    for i in range(0, len(placements_to_create), batch_size):
                        batch = placements_to_create[i:i + batch_size]
                        
                        # Create using core SQLAlchemy for better performance
                        for placement_data in batch:
                            placement = Placement(**placement_data)
                            db.add(placement)
                            placements_created += 1
                            
                except Exception as e:
                    logger.error(f"Error bulk inserting placements: {str(e)}")
                    # Re-raise to be caught by circuit breaker
                    raise
    
    logger.info(f"Successfully created {placements_created} placements for brief {brief_id}")
    return placements_created

async def process_keyword_placement_for_graph(ctx_or_redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Process keyword placements for a brief using graph-based approach.
    This function is used by the graph orchestrator for integrated brief processing.
    
    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        brief_id: ID of the brief
        force: Whether to force reprocessing of placements
        
    Returns:
        Dict[str, Any]: Results of the keyword placement process
    """
    logger.info(f"Processing keyword placements for brief {brief_id} (force={force})")
    
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and 'redis' in ctx_or_redis:
        redis = ctx_or_redis['redis']
    
    # Define the task key for consistent tracking
    task_key = f"task:brief_{brief_id}:keyword_placement"
    
    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement",
        brief_id=brief_id,
        task_function=_process_keyword_placement_core,
        function_args=[redis, brief_id, force],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True,
        completion_metadata={
            "force_reprocessing": force
        }
    )

async def _process_keyword_placement_core(redis: Redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Core implementation of keyword placement processing wrapped by the progress tracker.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        force: Whether to force reprocessing of placements
        
    Returns:
        Dict[str, Any]: Results of the keyword placement process
    """
    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction) first
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        extraction_status = await get_task_status_safely(redis, extraction_key, {})
        
        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {brief_id}, status: {extraction_status}"
            logger.warning(error_msg)
            
            return {
                "status": "dependency_not_met", 
                "message": "Keyword extraction must be completed first",
                "brief_id": brief_id
            }
    else:
        logger.info(f"Force flag enabled, skipping prerequisite check for brief {brief_id}")
    
    # Create task graph for keyword placement with a unique context ID
    task_graph = TaskGraph(f"keyword_placement_{brief_id}")
    
    # Add tasks to the graph with clear naming
    task_graph.add_task("check_existing_placements", check_existing_placements, brief_id, force)
    task_graph.add_task("get_keyword_suggestions", get_keyword_suggestions, brief_id, redis)
    
    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions():
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(brief_id, suggestions)
    
    task_graph.add_task("create_placements", create_placements_with_suggestions)
    
    # Define dependencies
    task_graph.add_dependency("get_keyword_suggestions", "check_existing_placements")
    task_graph.add_dependency("create_placements", "get_keyword_suggestions")
    
    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=2)
        
        # Process results
        if "check_existing_placements" in results and results["check_existing_placements"] is False:
            # Skip processing - placements already exist and force is False
            return {
                "status": "skipped",
                "message": f"Placements already exist for brief {brief_id}",
                "placements_created": 0
            }
        
        # Check for errors in any task
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({
                    "task": task_name,
                    "error": str(result)
                })
        
        # Get final result from create_placements task
        placements_created = 0
        if "create_placements" in results and not isinstance(results["create_placements"], Exception):
            placements_created = results["create_placements"]
        
        # Determine final status
        status = "failed" if errors else "completed"
        
        return {
            "status": status,
            "message": f"Created {placements_created} placements for brief {brief_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors
        }
        
    except Exception as e:
        logger.error(f"Error in keyword placement processing: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error processing keyword placements: {str(e)}",
            "placements_created": 0,
            "error": str(e)
        }

async def analyze_and_create_keyword_placements_core(ctx_or_redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Core implementation for keyword placement analysis.
    This function is used by both the direct ARQ task and wrapper functions.
    
    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        brief_id: ID of the brief
        force: Whether to force reprocessing of placements
    
    Returns:
        Dict[str, Any]: Results of the analysis and placement creation
    """
    logger.info(f"Running core keyword placement analysis for brief {brief_id} (force={force})")
    
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and 'redis' in ctx_or_redis:
        redis = ctx_or_redis['redis']
    
    # Define the task key for consistent tracking
    task_key = f"task:brief_{brief_id}:keyword_placement_core"
    
    # Use the standardized task execution pattern
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement_core",
        brief_id=brief_id,
        task_function=_run_keyword_placement_graph,
        function_args=[redis, brief_id, force],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=False
    )

async def _run_keyword_placement_graph(ctx_or_redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Run the keyword placement task graph.
    
    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        brief_id: ID of the brief
        force: Whether to force reprocessing of placements
    
    Returns:
        Dict[str, Any]: Results of the analysis and placement creation
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and 'redis' in ctx_or_redis:
        redis = ctx_or_redis['redis']
    
    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction)
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        extraction_status = await get_task_status_safely(redis, extraction_key, {})
        
        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {brief_id}, status: {extraction_status}"
            logger.warning(error_msg)
            
            return {
                "status": "dependency_not_met", 
                "message": "Keyword extraction must be completed first",
                "brief_id": brief_id
            }
    else:
        logger.info(f"Force flag enabled, skipping prerequisite check in _run_keyword_placement_graph for brief {brief_id}")
        
    # Create a dedicated task graph for this operation
    task_graph = TaskGraph(f"keyword_placement_core_{brief_id}")
    
    # Add tasks to the graph
    task_graph.add_task("check_existing_placements", check_existing_placements, brief_id, force)
    task_graph.add_task("get_keyword_suggestions", get_keyword_suggestions, brief_id, redis)
    
    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions():
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(brief_id, suggestions)
    
    task_graph.add_task("create_placements", create_placements_with_suggestions)
    
    # Define dependencies
    task_graph.add_dependency("get_keyword_suggestions", "check_existing_placements")
    task_graph.add_dependency("create_placements", "get_keyword_suggestions")
    
    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=2)
        
        # Process results
        if "check_existing_placements" not in results or results["check_existing_placements"] is False:
            # Skip processing - placements already exist and force is False
            logger.info(f"Skipping keyword placement for brief {brief_id} - placements already exist and force=False")
            return {
                "status": "skipped",
                "message": f"Placements already exist for brief {brief_id}",
                "placements_created": 0
            }
        
        # Check for failed tasks
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({
                    "task": task_name,
                    "error": str(result)
                })
                logger.error(f"Task {task_name} failed: {str(result)}")
        
        # Get final result from create_placements task
        placements_created = 0
        if "create_placements" in results and not isinstance(results["create_placements"], Exception):
            placements_created = results["create_placements"]
        
        # Determine status based on errors
        status = "failed" if errors else "completed"
        
        # Return detailed results
        return {
            "status": status,
            "message": f"Created {placements_created} placements for brief {brief_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors if errors else None
        }
    
    except Exception as e:
        logger.error(f"Error in core keyword placement analysis: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error in keyword placement analysis: {str(e)}",
            "placements_created": 0,
            "error": str(e)
        }

# Task Functions for the TaskGraph

async def check_existing_placements(brief_id: int, force: bool = False) -> bool:
    """
    Check if placements already exist for a brief.
    
    Args:
        brief_id: ID of the brief
        force: If True, will delete existing placements
        
    Returns:
        bool: True if processing should continue, False if it should be skipped
    """
    logger.info(f"Checking existing placements for brief {brief_id}, force={force}")
    
    # Set up circuit breaker for database operations
    db_circuit = CircuitBreaker("db-placements-check")
    
    try:
        # Use circuit breaker to protect against database failures
        return await db_circuit.execute(_check_existing_placements_internal, brief_id, force)
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error checking existing placements: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when checking placements")
            # Default to continuing processing if we can't check
            return True
            
        # For other errors, also default to continuing
        return True

async def _check_existing_placements_internal(brief_id: int, force: bool = False) -> bool:
    """
    Internal function to check existing placements with optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        force: If True, will delete existing placements
        
    Returns:
        bool: True if processing should continue, False if it should be skipped
    """
    async with optimized_transaction_pattern() as db:
        # Check if placements already exist
        async with db.begin():
            result = await db.execute(
                select(Placement)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(TrackedPage.brief_id == brief_id)
            )
            existing_placements = result.scalars().all()
        
        if not existing_placements:
            # No existing placements - continue processing
            return True
            
        if not force:
            # Placements exist and force is False - skip processing
            logger.info(f"Placements already exist for brief {brief_id}, skipping (use force=True to override)")
            return False
        
        # Placements exist and force is True - delete them
        logger.info(f"Force recalculation requested - removing {len(existing_placements)} existing placements for brief {brief_id}")
        
        # Perform deletion in batches to reduce lock contention
        batch_size = 100
        deleted_count = 0
        
        for i in range(0, len(existing_placements), batch_size):
            batch = existing_placements[i:i + batch_size]
            
            async with db.begin():
                for placement in batch:
                    await db.delete(placement)
                deleted_count += len(batch)
                
            # Log progress for large deletions
            if len(existing_placements) > batch_size:
                logger.info(f"Deleted {deleted_count}/{len(existing_placements)} placements")
        
        logger.info(f"Successfully deleted {deleted_count} existing placements")
        return True

async def process_ai_insights_for_graph(ctx_or_redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Process all AI insights for a brief using graph-based approach.
    Uses TaskGraph for better dependency management and concurrency control.
    
    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        brief_id: ID of the brief
        force: If True, force reprocessing even if already completed
        
    Returns:
        Dict[str, Any]: Results for all AI insights
    """
    logger.info(f"Processing AI insights for brief {brief_id} with force={force}")
    
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and 'redis' in ctx_or_redis:
        redis = ctx_or_redis['redis']
    
    # Define the task key for consistent tracking
    task_key = f"task:brief_{brief_id}:ai_insights"
    
    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="ai_insights",
        brief_id=brief_id,
        task_function=_process_ai_insights_core,
        function_args=[redis, brief_id, force],  # Pass force parameter to core function
        timeout=900,  # 15 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True
    )

async def _process_ai_insights_core(ctx_or_redis, brief_id: int, force: bool = False) -> Dict[str, Any]:
    """
    Core implementation of AI insights processing wrapped by the progress tracker.
    
    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        brief_id: ID of the brief
        force: If True, force reprocessing even if already completed
        
    Returns:
        Dict[str, Any]: Results for all AI insights
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and 'redis' in ctx_or_redis:
        redis = ctx_or_redis['redis']
        
    # Create task graph with a clear, unique context ID
    task_graph = TaskGraph(f"ai_insights_{brief_id}")
    
    # Add tasks to the graph
    task_graph.add_task("tracked_page_insights", process_tracked_page_insights_core, redis, brief_id)
    task_graph.add_task("competitor_insights", process_competitor_insights_core, redis, brief_id)
    task_graph.add_task("performance_insights", process_performance_insights_core, redis, brief_id)
    task_graph.add_task("update_metadata", update_ai_insights_metadata, brief_id)
    
    # Define dependencies
    task_graph.add_dependency("update_metadata", "tracked_page_insights")
    task_graph.add_dependency("update_metadata", "competitor_insights")
    task_graph.add_dependency("update_metadata", "performance_insights")
    
    try:
        # Execute the task graph with controlled concurrency
        results = await task_graph.execute(redis, max_concurrency=3)
        
        # Check for errors
        errors = []
        failed_tasks = 0
        for task_name, result in results.items():
            if isinstance(result, Exception):
                error_msg = f"Error in {task_name}: {str(result)}"
                errors.append({
                    "task": task_name,
                    "error": str(result),
                    "timestamp": datetime.now(UTC).isoformat()
                })
                failed_tasks += 1
                logger.error(f"Task {task_name} failed: {error_msg}")
        
        # Determine status based on errors
        completed_tasks = len(results) - failed_tasks
        status = "completed"
        if errors:
            status = "completed_with_errors" if completed_tasks > 0 else "failed"
            
        # Construct return data with detailed results  
        return {
            "tracked_page_insights": results.get("tracked_page_insights", {}),
            "competitor_insights": results.get("competitor_insights", {}),
            "performance_insights": results.get("performance_insights", {}),
            "status": status,
            "errors": errors,
            "completed_tasks": completed_tasks,
            "total_tasks": len(task_graph.tasks)
        }
        
    except Exception as e:
        logger.error(f"Error in AI insights processing: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error processing AI insights: {str(e)}",
            "error": str(e)
        }

async def process_tracked_page_insights_core(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Core implementation for processing tracked page insights.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of tracked page insights
    """
    logger.info(f"Processing tracked page insights for brief {brief_id}")
    
    # Get tracked pages using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-tracked-page-insights")
    
    try:
        tracked_pages = await circuit_breaker.execute(_get_tracked_pages, brief_id)
        
        if not tracked_pages:
            logger.warning(f"No tracked pages found for brief {brief_id}")
            return {"status": "no_tracked_pages", "brief_id": brief_id}
        
        # Define how to process an individual tracked page
        async def process_page(tracked_page):
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)
            
            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                brief_id=brief_id,
                task_name=f"tracked_page_insights_{tracked_page.id}",
                job_func_name="generate_tracked_page_ai_insights",
                job_args={"tracked_page_id": tracked_page.id},
                timeout=WAIT_TIMEOUT
            )
        
        # Process all tracked pages using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            brief_id=brief_id,
            task_name="tracked_page_insights",
            items=tracked_pages,
            process_item_func=process_page,
            concurrency_limit=3,
            item_name="tracked page"
        )
        
        # Format the results by tracked page ID
        formatted_results = {}
        
        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, dict) and 'results' in results:
            # Get results from the nested dictionary
            formatted_results = results['results']
        else:
            # Fallback to our original logic
            for i, tracked_page in enumerate(tracked_pages):
                try:
                    if i < len(results):
                        formatted_results[f"page_{tracked_page.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for tracked page {tracked_page.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"page_{tracked_page.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "tracked_page_id": tracked_page.id
                    }
        
        return {"status": "success", "results": formatted_results}
    
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in tracked page insights: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}
        
        return {"status": "error", "message": str(e)}

async def _get_tracked_pages(brief_id: int) -> List[TrackedPage]:
    """
    Get tracked pages for a brief using optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        
    Returns:
        List[TrackedPage]: List of tracked pages
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = (
                select(TrackedPage)
                .where(
                    TrackedPage.brief_id == brief_id,
                    TrackedPage.is_deleted == False
                )
            )
            result = await session.execute(stmt)
            return result.scalars().all()

async def process_competitor_insights_core(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Core implementation for processing competitor insights.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of competitor insights
    """
    logger.info(f"Processing competitor insights for brief {brief_id}")
    
    # Get competitors using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-competitor-insights")
    
    try:
        competitors = await circuit_breaker.execute(_get_competitors, brief_id)
        
        if not competitors:
            logger.warning(f"No competitors found for brief {brief_id}")
            return {"status": "no_competitors", "brief_id": brief_id}
        
        # Define how to process an individual competitor
        async def process_competitor(competitor):
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("competitor_insights", competitor.id)
            
            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                brief_id=brief_id,
                task_name=f"competitor_insights_{competitor.id}",
                job_func_name="generate_competitor_ai_insights",
                job_args={"brief_competitor_id": competitor.id},
                timeout=WAIT_TIMEOUT
            )
        
        # Process all competitors using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            brief_id=brief_id,
            task_name="competitor_insights",
            items=competitors,
            process_item_func=process_competitor,
            concurrency_limit=3,
            item_name="competitor"
        )
        
        # Format the results by competitor ID
        formatted_results = {}
        
        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, dict) and 'results' in results:
            # Get results from the nested dictionary
            formatted_results = results['results']
        else:
            # Fallback to our original logic
            for i, competitor in enumerate(competitors):
                try:
                    if i < len(results):
                        formatted_results[f"competitor_{competitor.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for competitor {competitor.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"competitor_{competitor.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "competitor_id": competitor.id
                    }
        
        return {"status": "success", "results": formatted_results}
    
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in competitor insights: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}
        
        return {"status": "error", "message": str(e)}

async def _get_competitors(brief_id: int) -> List[BriefCompetitor]:
    """
    Get competitors for a brief using optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        
    Returns:
        List[BriefCompetitor]: List of competitors
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = (
                select(BriefCompetitor)
                .where(
                    BriefCompetitor.brief_id == brief_id,
                    BriefCompetitor.is_deleted == False
                )
            )
            result = await session.execute(stmt)
            return result.scalars().all()

async def process_performance_insights_core(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Core implementation for processing performance insights.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of performance insights
    """
    logger.info(f"Processing performance insights for brief {brief_id}")
    
    # Get performance metrics using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-performance-insights")
    
    try:
        metrics = await circuit_breaker.execute(_get_performance_metrics, brief_id)
        
        if not metrics:
            logger.warning(f"No performance metrics found for brief {brief_id}")
            return {"status": "no_metrics", "brief_id": brief_id}
        
        # Generate deterministic job ID
        job_id = get_deterministic_job_id("performance_insights", metrics.id)
        
        # Execute the ARQ job with progress tracking
        result = await execute_arq_job_with_progress(
            redis=redis,
            brief_id=brief_id,
            task_name=f"performance_insights_{metrics.id}",
            job_func_name="generate_performance_metrics_insights",
            job_args={"metrics_id": metrics.id},
            timeout=WAIT_TIMEOUT
        )
        
        return {
            "status": "success",
            "result": result if result else {"status": "completed", "metrics_id": metrics.id}
        }
        
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in performance insights: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}
        
        return {"status": "error", "message": str(e)}

async def _get_performance_metrics(brief_id: int) -> Optional[PerformanceMetrics]:
    """
    Get latest performance metrics for a brief using optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        
    Returns:
        Optional[PerformanceMetrics]: Latest performance metrics or None if not found
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = (
                select(PerformanceMetrics)
                .join(TrackedPage)
                .where(TrackedPage.brief_id == brief_id)
                .order_by(PerformanceMetrics.date.desc())
                .limit(1)
            )
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

async def update_ai_insights_metadata(brief_id: int, 
                                      tracked_page_insights: Dict[str, Any] = None,
                                      competitor_insights: Dict[str, Any] = None,
                                      performance_insights: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Update brief metadata with AI insights information.
    
    Args:
        brief_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights
        
    Returns:
        Dict[str, Any]: Updated metadata
    """
    logger.info(f"Updating AI insights metadata for brief {brief_id}")
    
    # Default empty values if not provided
    tracked_page_insights = tracked_page_insights or {}
    competitor_insights = competitor_insights or {}
    performance_insights = performance_insights or {}
    
    # Create circuit breaker for database operations
    circuit_breaker = CircuitBreaker("db-metadata-update")
    
    try:
        return await circuit_breaker.execute(
            _update_brief_metadata,
            brief_id,
            tracked_page_insights,
            competitor_insights,
            performance_insights
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error updating brief metadata: {error_type}: {str(e)}")
        
        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}
        
        return {"status": "error", "message": str(e)}

async def _update_brief_metadata(brief_id: int,
                                tracked_page_insights: Dict[str, Any],
                                competitor_insights: Dict[str, Any],
                                performance_insights: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update brief metadata with AI insights information using optimized transaction pattern.
    
    Args:
        brief_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights
        
    Returns:
        Dict[str, Any]: Updated metadata
    """
    async with optimized_transaction_pattern() as session:
        # Step 1: Query with short transaction
        async with session.begin():
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.error(f"Brief {brief_id} not found when updating insights")
                return {"status": "error", "message": f"Brief {brief_id} not found"}
        
        # Step 2: Prepare metadata
        existing_metadata = brief.brief_metadata or {}
        
        # Count completed insights
        tracked_pages_count = len(tracked_page_insights.get("results", {}))
        competitors_count = len(competitor_insights.get("results", {}))
        performance_status = "completed" if performance_insights.get("status") == "success" else "failed"
        
        # Create summary
        insights_summary = {
            "tracked_pages": tracked_pages_count,
            "competitors": competitors_count,
            "performance": performance_status,
            "completed_at": datetime.now(UTC).isoformat()
        }
        
        # Update metadata with insights summary
        metadata = {
            **existing_metadata,
            "ai_insights_completed_at": datetime.now(UTC).isoformat(),
            "ai_insights_summary": insights_summary
        }
        
        # Step 3: Update with new transaction
        async with session.begin():
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.error(f"Brief {brief_id} not found when updating insights metadata")
                return {"status": "error", "message": f"Brief {brief_id} not found"}
            
            brief.brief_metadata = metadata
        
        return {
            "status": "success",
            "insights_summary": insights_summary
        }

async def get_keyword_placements(
    brief_id: int,
    db: AsyncSession
) -> List[Dict[str, Any]]:
    """
    Get keyword placement suggestions for a brief.
    
    Args:
        brief_id: ID of the brief
        db: Database session
        
    Returns:
        List of keyword placement suggestions
    """
    # Get keyword and heading data
    keyword_data, heading_data, _ = await fetch_keyword_and_heading_data(brief_id)
    
    if not keyword_data:
        logger.warning(f"No keywords found for brief {brief_id}")
        return []
    
    if not heading_data:
        logger.warning(f"No headings found for brief {brief_id}")
        return []
    
    # Get AI suggestions
    analyzer = KeywordPlacementAnalyzer()
    suggestions = await analyzer.analyze_keyword_placements(keyword_data, heading_data)
    return suggestions

# Export functions to be available to the task orchestrator
exports = {
    # Main graph functions
    "process_keyword_placement_for_graph": process_keyword_placement_for_graph,
    "process_ai_insights_for_graph": process_ai_insights_for_graph,
    
    # Core implementations that can be reused
    "process_tracked_page_insights_core": process_tracked_page_insights_core,
    "process_competitor_insights_core": process_competitor_insights_core,
    "process_performance_insights_core": process_performance_insights_core,
    
    # Helper functions
    "get_keyword_suggestions": get_keyword_suggestions,
    "create_placements": create_placements,
    "update_ai_insights_metadata": update_ai_insights_metadata,
    "analyze_and_create_keyword_placements_core": analyze_and_create_keyword_placements_core
} 