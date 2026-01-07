"""
Module: insights_tasks.py
Contains functions:
  - analyze_and_create_keyword_placements
Moved from keyword_placement.py.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, cast

from arq import ArqRedis
from langfuse import observe
from loguru import logger
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import and_, exists, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.db_optimization import TaskGraph, optimized_transaction_pattern

# Import task helper functions for standardized progress tracking
from src.app.core.utils.task_helpers import (
    execute_arq_job_with_progress,
    execute_batch_tasks_with_progress,
    execute_task_with_progress,
)
from src.app.core.worker.constants import HTTP_TIMEOUT, WAIT_TIMEOUT
from src.app.core.worker.utils import (
    get_deterministic_job_id,
    get_task_status_safely,
)
from src.app.models.enums import LanguageEnum
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    Keyword,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    SnapshotHeading,
)
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage
from src.app.services.ai_service import AIService


class KeywordPlacementAnalyzer:
    """Analyzes and suggests keyword placements for headings in a page.

    Uses OpenAI's AI capabilities with proper circuit breaker and timeout handling.
    """

    def __init__(self, worker_ctx: Mapping[str, Any] | None = None) -> None:
        """Initialize the analyzer with OpenAI service and circuit breakers.

        Args:
            worker_ctx: Optional worker context for resource sharing
        """
        # Use AIService from context if available
        if worker_ctx and "ai_service" in worker_ctx:
            self.ai_service = worker_ctx["ai_service"]
        else:
            self.ai_service = AIService()

        # Database circuit breaker for database operations
        self.db_circuit = CircuitBreaker(
            name="db-keyword-placement", failure_threshold=5, recovery_timeout=30, timeout=30
        )

    @observe(name="analyze_keyword_placements", as_type="generation")
    async def analyze_keyword_placements(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
        only_missing: bool = False,
        tracked_page_url: str | None = None,
        language: str | None = None,
        focus_keyword: str | None = None,
        focus_keyword_intents: str | None = None,  # 0-3
        timeout: float = HTTP_TIMEOUT,
    ) -> list[dict[str, Any]]:
        """Analyze keyword placements in headlines using AI with proper timeouts and circuit breaker.

        Args:
            keywords: list of tuples (keyword_text, keyword_id)
            headings: list of tuples (heading_text, heading_id)
            timeout: API call timeout in seconds (defaults to HTTP_TIMEOUT)

        Returns:
            list of keyword placement suggestions
        """
        # Validate inputs
        if not keywords:
            logger.warning("No keywords provided for placement analysis")
            return []

        if not headings:
            logger.warning("No headings provided for placement analysis")
            return []

        # Construct the OpenAI prompt
        prompt = self._build_analysis_prompt(keywords, headings, only_missing)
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
                    model=settings.OPENAI_MODEL_FOR_PLACEMENT,
                    temperature=0.1,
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
                    temperature=0.1,
                    use_extraction_circuit=True,
                    max_tokens=4096,  # Use the maximum allowed for chat completion
                )
                content = response.choices[0].message.content
                logger.info("OpenAI API call completed successfully using fallback method")

            # Clean up the content by removing markdown code blocks if present
            content = self._clean_response_content(content)

            # Parse the response directly without circuit breaker since it's a synchronous operation
            return self._parse_ai_response(content)

        except TimeoutError:
            logger.error(f"OpenAI API call timed out after {timeout}s")
            raise TimeoutError(f"OpenAI API timeout after {timeout} seconds")
        except Exception as e:
            error_type = type(e).__name__
            logger.error(f"Error in keyword placement analysis: {error_type}: {str(e)}")

            if "Circuit" in error_type or "Circuit" in str(e):
                raise RuntimeError(f"OpenAI service unavailable: {str(e)}")

            if "Rate" in error_type or "rate limit" in str(e).lower():
                logger.warning("Rate limit exceeded for OpenAI API")
                raise RuntimeError("OpenAI rate limit exceeded. Please try again in a few minutes.")

            # Generic error fallback
            raise RuntimeError(f"Failed to analyze keyword placements: {str(e)}")

    def _build_analysis_prompt(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
        only_missing: bool,
        tracked_page_url: str | None = None,
        language: str | None = "de",
        focus_keyword: str | None = None,
        focus_keyword_intents: str | None = None,  # 0-3
    ) -> str:
        """Build the prompt for OpenAI API based on keywords and headings.

        Args:
            keywords: list of tuples (keyword_text, keyword_id), sorted by SEO value (highest first)
            headings: list of tuples (heading_text, heading_id), sorted by page order; heading_text includes level (H1-H6)
            only_missing: whether to include only missing keywords (downstream logic decides what is "missing")
            page_url: optional page URL (helps infer page intent / context)
            focus_keyword: optional primary keyword for the page
            focus_keyword_intent: optional intent code for the focus keyword (0-3)

        Returns:
            Prompt string for OpenAI API
        """

        # Optional context block (only included if provided)
        context_lines = []
        if tracked_page_url:
            context_lines.append(f"- Page URL: {tracked_page_url}")
        if focus_keyword:
            context_lines.append(f"- Focus Keyword: {focus_keyword}")
        if focus_keyword_intents is not None:
            context_lines.append(
                f"- Focus Keyword Intent (0-3): {", ".join(focus_keyword_intents)}"
            )

        context_block = ""
        if context_lines:
            context_block = "PAGE CONTEXT:\n" + "\n".join(context_lines) + "\n\n"

        # Preserve your existing behavior for only_missing
        optional_block = (
            "- Re-using the same keywords for different headlines is allowed ONLY if it is logically justified "
            "by distinct subtopics and you keep repetition low. Prefer ONE primary placement per keyword.\n"
            "- Make sure every headline has at least 1 suggestion.\n"
            if not only_missing
            else ""
        )

        return f"""You are an expert Senior SEO Manager optimizing for {language}-language search.
You are mapping researched SEO keywords to webpage headlines for Allianz brand and products.

You are given:
- HEADLINES as tuples (headline_text, headline_id), sorted by occurrence on the page. Headline text is labeled with its level (H1-H6).
- KEYWORDS as tuples (keyword_text, keyword_id), sorted by SEO value (highest priority first).

{context_block}WORKFLOW (do this internally, but do NOT output intermediate steps):
1) Infer keyword intent code(s) for each keyword (use only for decision-making; do not output it):
   0 = Navigational (brand, company pages)
   1 = Informational (how-to, definitions, research)
   2 = Commercial (comparisons, reviews, evaluation)
   3 = Transactional (buy, signup, apply, request quote)

2) Distribute keywords to headlines (final output is only the mapping lines):
   - Match keyword meaning and intent to the most semantically relevant headline and the likely page intent.
   - Cluster closely related keywords under the same headline when they represent the same subtopic.
   - Secondary-intent keywords are acceptable if they expand topical coverage without changing the subtopic.
   - Do NOT rewrite, paraphrase, or “improve” any headline text (headlines are fixed).
   - Prefer assigning each keyword to ONE primary headline. Re-use a keyword only when it serves clearly distinct subtopics
     or is necessary to provide coverage across the page (keep repetition minimal).
   - Balance distribution: avoid concentrating too many keywords in a single headline (aim that no headline exceeds ~15–20%
     of total provided keywords, unless the page has very few headlines and this is impossible).
   - Respect hierarchy:
     * Prioritize higher-value keywords for higher-level headlines (H1/H2).
     * Assign informational keywords to question-based headlines when relevant.
     * Match coverage/benefit keywords to benefit-focused headlines.
   - For any headline level lower than H2 (H3, H4, H5, H6), output MAX 3 keyword suggestions.
   - Reject keywords fundamentally misaligned with the page purpose by not assigning them anywhere.

OUTPUT FORMAT (strict):
headline_id; keyword_id1, keyword_id2, keyword_id3, ...

IMPORTANT OUTPUT RULES:
- Output ONLY the mapping lines in the specified format. No section headers. No explanations. No commentary.
- Output keyword IDs ONLY (never keyword text).
- Do not apply markdown or HTML. No code fences. No code tags, e.g.```, or ```python or ```json tags. Just plain text.
- Do not leave out any given headlines. Output MUST have exactly the same number of lines as HEADLINES.
{optional_block}---------------------
HEADLINES: {headings}
KEYWORDS: {keywords}
"""

    def _clean_response_content(self, content: str) -> str:
        """Clean up the response content by removing markdown code blocks.

        Args:
            content: Raw response content

        Returns:
            Cleaned content
        """
        # Remove markdown code block indicators
        lines = content.split("\n")
        cleaned_lines = []
        skip_current_line = False

        for line in lines:
            # Skip if this line contains only the code block marker
            if line.strip() == "```":
                skip_current_line = True
                continue

            # Skip if this line starts a language-specific block
            if line.strip().startswith("```") and len(line.strip()) > 3:
                skip_current_line = True
                continue

            if not skip_current_line:
                cleaned_lines.append(line)
            else:
                skip_current_line = False

        return "\n".join(cleaned_lines)

    def _parse_ai_response(self, content: str) -> list[dict[str, Any]]:
        """Parse the AI response into structured keyword placement suggestions.

        Args:
            content: Raw AI response text

        Returns:
            list of structured suggestions with headline_id and suggestions list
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
                result.append({"headline_id": headline_id, "suggestions": suggestions})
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

    keywords: list[dict[str, Any]] = Field(..., description="List of keywords with id, text, and score")
    headings: list[dict[str, Any]] = Field(..., description="List of headings with id, level, text, and position")
    focus_keyword: str = Field(..., description="The focus keyword for the page")
    content: str = Field(..., description="The page content")
    language: str = Field(..., description="The language code")


async def fetch_keyword_and_heading_data(
    document_id: int, only_missing: bool = False
) -> tuple[list[tuple[str, int]], list[tuple[str, int]], int | None]:
    """Fetch keyword and heading data for a brief with optimized transaction handling.

    Args:
        document_id: ID of the brief
        only_missing: Flag to indicate if only missing keywords/headings should be fetched

    Returns:
        Tuple containing:
        - list of keyword tuples (keyword_text, keyword_id)
        - list of heading tuples (heading_text, heading_id)
        - ID of the tracked page (or None if not found)
    """
    keyword_data = []
    heading_data = []
    tracked_page_id = None

    async with optimized_transaction_pattern() as db:
        # Step 1: Get brief keywords
        async with db.begin():
            bk_query = (
                select(BriefKeyword)
                .where(
                    BriefKeyword.document_id == document_id,
                    BriefKeyword.suggested == True,
                    BriefKeyword.is_deleted == False,
                )
                .join(Keyword)
                .order_by(Keyword.volume.desc().nullslast())
            )
            if only_missing:
                # Filter to brief keywords that have NO (active) placements
                placement_exists = (
                    select(literal(1))
                    .select_from(Placement)
                    .where(
                        and_(
                            Placement.brief_keyword_id == BriefKeyword.id,
                            Placement.is_deleted.is_(False),
                        )
                    )
                    .limit(1)
                )
                bk_query = bk_query.where(~exists(placement_exists))

            result_bk = await db.execute(bk_query)
            brief_keywords = result_bk.scalars().all()

            # Get tracked pages
            result_tp = await db.execute(
                select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            )
            tracked_pages = result_tp.scalars().all()

            # If no keywords or tracked pages, return early
            if not brief_keywords or not tracked_pages:
                return [], [], None

            tracked_page_id = tracked_pages[0].id

            # Get the latest snapshot
            result_ps = await db.execute(
                select(PageSnapshot)
                .where(PageSnapshot.tracked_page_id == tracked_page_id)
                .order_by(PageSnapshot.scraped_at.desc())
                .limit(1)
            )
            snapshot = result_ps.scalar_one_or_none()

            # If no snapshot, return early
            if not snapshot:
                return [], [], tracked_page_id

            # Get headings
            result = await db.execute(
                select(SnapshotHeading)
                .where(SnapshotHeading.snapshot_id == snapshot.id)
                .order_by(SnapshotHeading.position)
            )
            headings: Sequence[SnapshotHeading] = result.scalars().all()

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


async def fetch_document_basic_data(
    document_id: int, db: AsyncSession
) -> tuple[str | None, str | None, str | None, str | None]:
    """Fetch tracked_page_url, language, focus_keyword, focus_keyword_intent for a brief.

    Args:
        document_id: ID of the brief.
        db: Database session.

    Returns:
        A tuple of (tracked_page_url, language, focus_keyword, focus_keyword_intent)
        or None if the brief is not found.
    """
    stmt = (
        select(
            # URL of (effectively) the "first" tracked page
            TrackedPage.main_url,
            Brief.language,
            Brief.focus_keyword,
            Keyword.intent,
        )
        .select_from(Brief)
        .outerjoin(
            TrackedPage,
            TrackedPage.document_id == Brief.id,
        )
        .outerjoin(
            BriefKeyword,
            and_(
                BriefKeyword.document_id == Brief.id,
                BriefKeyword.is_primary.is_(True),
                BriefKeyword.is_deleted.is_(False),
            ),
        )
        .outerjoin(
            Keyword,
            and_(
                Keyword.id == BriefKeyword.keyword_id,
                # keep same semantics as before: must match focus_keyword
                Keyword.keyword_text == Brief.focus_keyword,
            ),
        )
        .where(Brief.id == document_id)
        # Ensure we pick a deterministic "first" tracked page
        .order_by(TrackedPage.id)
        .limit(1)
    )

    result = await db.execute(stmt)
    row = result.one_or_none()

    if row is None:
        logger.warning("Document %s not found in database", document_id)
        return (None, None, None, None)

    tracked_page_url, language_enum, focus_keyword, focus_keyword_intent = cast(
        tuple[str | None, LanguageEnum, str | None, str | None],
        row,
    )

    language = language_enum.value if language_enum else None

    return tracked_page_url, language, focus_keyword, focus_keyword_intent


async def get_keyword_suggestions(
    document_id: int,
    only_missing: bool = False,
    ctx_or_redis: Mapping[str, Any] | Redis | None = None,
) -> list[dict[str, Any]]:
    """Get keyword placement suggestions for a brief.

    Args:
        document_id: ID of the brief
        ctx_or_redis: Optional worker context or Redis client

    Returns:
        list of keyword placement suggestions
    """
    logger.info(f"Getting keyword placement suggestions for brief {document_id}")

    # Extract worker context if available
    worker_ctx = None
    if isinstance(ctx_or_redis, Mapping):
        worker_ctx = ctx_or_redis

    # Use our helper function to get keyword and heading data
    keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
        document_id, only_missing
    )

    if not keyword_data:
        logger.warning(f"No keywords found for brief {document_id}")
        return []

    if not heading_data:
        logger.warning(f"No headings found for brief {document_id}")
        return []

    async with optimized_transaction_pattern() as db:
        tracked_page_url, language, focus_keyword, focus_keyword_intents = (
            await fetch_document_basic_data(document_id, db)
        )

    # Get AI suggestions using the AIService
    analyzer = KeywordPlacementAnalyzer(worker_ctx)
    try:
        suggestions = await analyzer.analyze_keyword_placements(
            keyword_data,
            heading_data,
            only_missing,
            tracked_page_url=tracked_page_url,
            language=language,
            focus_keyword=focus_keyword,
            focus_keyword_intents=focus_keyword_intents,
        )

        if not suggestions:
            logger.warning(f"No keyword placement suggestions generated for brief {document_id}")
            return []

        return suggestions
    except Exception as e:
        logger.error(f"Error getting keyword placement suggestions: {str(e)}")
        # Return empty list on error, the parent function will handle this case
        return []


async def create_placements(
    document_id: int,
    suggestions: list[dict[str, Any]] | None = None,
    force: bool = False,
    only_missing: bool = False,
) -> int:
    """Create placement records from AI suggestions.

    Args:
        document_id: ID of the brief
        suggestions: list of keyword placement suggestions (if None, will be fetched)

    Returns:
        Number of placements created
    """
    logger.info(f"Creating placements for brief {document_id}")

    # Set up circuit breakers
    db_circuit = CircuitBreaker("db-placements-create")

    # If suggestions were not passed, fetch them
    if suggestions is None:
        try:
            logger.info(f"No suggestions provided to create_placements, fetching them for brief {document_id}")
            suggestions = await get_keyword_suggestions(document_id)
        except Exception as e:
            logger.error(f"Error fetching keyword suggestions: {str(e)}")
            return 0

    if not suggestions:
        logger.warning(f"No suggestions available for creating placements for brief {document_id}")
        return 0

    # Create placements with circuit breaker protection
    try:
        return await db_circuit.execute(
            _create_placements_internal,
            document_id,
            suggestions,
            force=force,
            only_missing=only_missing,
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error creating placements: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when creating placements")
            return 0

        return 0


async def _create_placements_internal(
    document_id: int,
    suggestions: list[dict[str, Any]],
    force: bool = False,
    only_missing: bool = False,
) -> int:
    """Internal function to create placement records with optimized transaction pattern.

    Args:
        document_id: ID of the brief
        suggestions: list of keyword placement suggestions

    Returns:
        Number of placements created
    """
    placements_created = 0
    placements_deleted = 0

    async with optimized_transaction_pattern() as db:
        # Step 1: Get tracked pages with a single transaction
        async with db.begin():
            result = await db.execute(
                select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            )
            tracked_pages = result.scalars().all()

            if not tracked_pages:
                logger.warning(f"No tracked pages found for brief {document_id}")
                return 0

            tracked_page = tracked_pages[0]

            # Pre-fetch all headings and brief keywords to optimize
            heading_ids = [suggestion["headline_id"] for suggestion in suggestions]
            headings = {}

            if heading_ids:
                heading_result = await db.execute(select(SnapshotHeading).where(SnapshotHeading.id.in_(heading_ids)))
                headings = {h.id: h for h in heading_result.scalars().all()}

            # Get all unique keyword IDs
            keyword_ids = set()
            for suggestion in suggestions:
                keyword_ids.update(suggestion["suggestions"])

            brief_keywords = {}
            if keyword_ids:
                keyword_result = await db.execute(select(BriefKeyword).where(BriefKeyword.id.in_(keyword_ids)))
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
                placements_to_create.append(
                    {
                        "brief_keyword_id": brief_keyword.id,
                        "snapshot_heading_id": heading.id,
                        "manual": False,  # AI-suggested
                        "tracked_page_id": tracked_page.id,
                        "keyword_id": brief_keyword.keyword_id,
                        "position": position,
                        "date": now,
                        "created_at": now,
                        "updated_at": now,
                    }
                )

        # Step 3: Batch create placements in a new transaction
        if placements_to_create:
            async with db.begin():
                from src.app.models.seo import Placement

                if force and not only_missing:
                    # Delete existing placements for this brief and tracked page
                    delete_result = await db.execute(
                        select(Placement)
                        .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                        .where(
                            TrackedPage.document_id == document_id,
                            TrackedPage.id == tracked_page.id,
                        )
                    )
                    existing_placements = delete_result.scalars().all()

                    if existing_placements:
                        for placement in existing_placements:
                            await db.delete(placement)
                        placements_deleted = len(existing_placements)

                try:
                    # Use a more efficient bulk insert approach
                    # Process in batches to avoid PostgreSQL limitations
                    batch_size = 100
                    for i in range(0, len(placements_to_create), batch_size):
                        batch = placements_to_create[i : i + batch_size]

                        # Create using core SQLAlchemy for better performance
                        for placement_data in batch:
                            placement = Placement(**placement_data)
                            db.add(placement)
                            placements_created += 1

                except Exception as e:
                    logger.error(f"Error bulk inserting placements: {str(e)}")
                    # Re-raise to be caught by circuit breaker
                    raise
    if force and not only_missing:
        logger.info(
            f"Deleted {placements_deleted} existing placements for brief {document_id}"
        )
    logger.info(f"Successfully created {placements_created} placements for brief {document_id}")
    return placements_created


async def process_keyword_placement_for_graph(
    ctx_or_redis: Mapping[str, Any] | Redis | None,
    document_id: int,
    force: bool = False,
    only_missing: bool = False,
) -> dict[str, Any]:
    """Process keyword placements for a brief using graph-based approach. This function is used by the graph
    orchestrator for integrated brief processing.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the keyword placement process
    """
    logger.info(f"Processing keyword placements for brief {document_id} (force={force})")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, Mapping) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]

    assert isinstance(redis, Redis), "Redis client not found in context"
    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:keyword_placement"

    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement",
        document_id=document_id,
        task_function=_process_keyword_placement_core,
        function_args=[redis, document_id, force, only_missing],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True,
        completion_metadata={"force_reprocessing": force},
    )


async def _process_keyword_placement_core(
    redis: Redis, document_id: int, force: bool = False, only_missing: bool = False
) -> dict[str, Any]:
    """Core implementation of keyword placement processing wrapped by the progress tracker.

    Args:
        redis: Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the keyword placement process
    """
    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction) first
        extraction_key = f"task:document_{document_id}:keyword_extraction"
        extraction_status: dict[str, Any] = await get_task_status_safely(redis, extraction_key, {})

        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {document_id}, status: {extraction_status}"
            logger.warning(error_msg)

            return {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": document_id,
            }
    else:
        logger.info(f"Force flag enabled, skipping prerequisite check for brief {document_id}")

    # Create task graph for keyword placement with a unique context ID
    task_graph = TaskGraph(f"keyword_placement_{document_id}")

    # Add tasks to the graph with clear naming
    task_graph.add_task("check_existing_placements", check_existing_placements, document_id, force)
    task_graph.add_task(
        "get_keyword_suggestions",
        get_keyword_suggestions,
        document_id,
        only_missing,
        redis,
    )

    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions() -> int:
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(
            document_id, suggestions, force=force, only_missing=only_missing
        )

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
                "message": f"Placements already exist for brief {document_id}",
                "placements_created": 0,
            }

        # Check for errors in any task
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({"task": task_name, "error": str(result)})

        # Get final result from create_placements task
        placements_created = 0
        if "create_placements" in results and not isinstance(results["create_placements"], Exception):
            placements_created = results["create_placements"]

        # Determine final status
        status = "failed" if errors else "completed"

        return {
            "status": status,
            "message": f"Created {placements_created} placements for brief {document_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"Error in keyword placement processing: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error processing keyword placements: {str(e)}",
            "placements_created": 0,
            "error": str(e),
        }


async def analyze_and_create_keyword_placements_core(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Core implementation for keyword placement analysis. This function is used by both the direct ARQ task and
    wrapper functions.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the analysis and placement creation
    """
    logger.info(f"Running core keyword placement analysis for brief {document_id} (force={force})")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:keyword_placement_core"

    # Use the standardized task execution pattern
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="keyword_placement_core",
        document_id=document_id,
        task_function=_run_keyword_placement_graph,
        function_args=[redis, document_id, force],
        timeout=600,  # 10 minutes timeout
        progress_update_interval=5,
        should_update_metadata=False,
    )


async def _run_keyword_placement_graph(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Run the keyword placement task graph.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the brief
        force: Whether to force reprocessing of placements

    Returns:
        dict[str, Any]: Results of the analysis and placement creation
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Skip dependency check if force=True (for explicit recalculation API calls)
    if not force:
        # Check prerequisite task completion (keyword_extraction)
        extraction_key = f"task:document_{document_id}:keyword_extraction"
        extraction_status: dict[str, Any] = await get_task_status_safely(redis, extraction_key, {})

        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {document_id}, status: {extraction_status}"
            logger.warning(error_msg)

            return {
                "status": "dependency_not_met",
                "message": "Keyword extraction must be completed first",
                "document_id": document_id,
            }
    else:
        logger.info(
            f"Force flag enabled, skipping prerequisite check in _run_keyword_placement_graph for brief {document_id}"
        )

    # Create a dedicated task graph for this operation
    task_graph = TaskGraph(f"keyword_placement_core_{document_id}")

    # Add tasks to the graph
    task_graph.add_task("check_existing_placements", check_existing_placements, document_id, force)
    task_graph.add_task("get_keyword_suggestions", get_keyword_suggestions, document_id, redis)

    # Define a wrapper function to use the results from get_keyword_suggestions
    async def create_placements_with_suggestions() -> int:
        # This will only be called after get_keyword_suggestions completes
        # task_graph.results will contain the results of completed tasks
        suggestions = task_graph.results.get("get_keyword_suggestions")
        return await create_placements(document_id, suggestions)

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
            logger.info(f"Skipping keyword placement for brief {document_id} - placements already exist and force=False")
            return {
                "status": "skipped",
                "message": f"Placements already exist for brief {document_id}",
                "placements_created": 0,
            }

        # Check for failed tasks
        errors = []
        for task_name, result in results.items():
            if isinstance(result, Exception):
                errors.append({"task": task_name, "error": str(result)})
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
            "message": f"Created {placements_created} placements for brief {document_id}",
            "placements_created": placements_created,
            "tasks_completed": len([t for t in results if not isinstance(results[t], Exception)]),
            "total_tasks": len(task_graph.tasks),
            "errors": errors if errors else None,
        }

    except Exception as e:
        logger.error(f"Error in core keyword placement analysis: {str(e)}")
        return {
            "status": "failed",
            "message": f"Error in keyword placement analysis: {str(e)}",
            "placements_created": 0,
            "error": str(e),
        }


# Task Functions for the TaskGraph


async def check_existing_placements(document_id: int, force: bool = False) -> bool:
    """Check if placements already exist for a brief.

    Args:
        document_id: ID of the brief
        force: If True, will delete existing placements

    Returns:
        bool: True if processing should continue, False if it should be skipped
    """
    logger.info(f"Checking existing placements for brief {document_id}, force={force}")

    # Set up circuit breaker for database operations
    db_circuit = CircuitBreaker("db-placements-check")

    try:
        # Use circuit breaker to protect against database failures
        return await db_circuit.execute(_check_existing_placements_internal, document_id, force)
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error checking existing placements: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            logger.warning("Database service unavailable when checking placements")
            # Default to continuing processing if we can't check
            return True

        # For other errors, also default to continuing
        return True


async def _check_existing_placements_internal(document_id: int, force: bool = False) -> bool:
    """Internal function to check existing placements with optimized transaction pattern.

    Args:
        document_id: ID of the brief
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
                .where(TrackedPage.document_id == document_id)
            )
            existing_placements = result.scalars().all()

            # Delete placements where the BriefKeyword.suggested is set to False
            delete_result = await db.execute(
                select(Placement)
                .join(BriefKeyword, Placement.brief_keyword_id == BriefKeyword.id)
                .join(TrackedPage, Placement.tracked_page_id == TrackedPage.id)
                .where(
                    TrackedPage.document_id == document_id,
                    BriefKeyword.suggested == False,
                )
            )

            existing_placements = delete_result.scalars().all()

            if existing_placements:
                for placement in existing_placements:
                    await db.delete(placement)
                placements_deleted = len(existing_placements)
                logger.info(
                    f"Deleted {placements_deleted} existing placements for brief {document_id}"
                )
        if not existing_placements:
            # No existing placements - continue processing
            return True

        if not force:
            # Placements exist and force is False - skip processing
            logger.info(f"Placements already exist for brief {document_id}, skipping (use force=True to override)")
            return False

        return True


async def process_ai_insights_for_graph(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Process all AI insights for a document using graph-based approach. Uses TaskGraph for better dependency
    management and concurrency control.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the document
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results for all AI insights
    """
    logger.info(f"Processing AI insights for document {document_id} with force={force}")

    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Define the task key for consistent tracking
    task_key = f"task:document_{document_id}:ai_insights"

    # Use the standardized task execution pattern with progress tracking
    return await execute_task_with_progress(
        redis=redis,
        task_key=task_key,
        task_name="ai_insights",
        document_id=document_id,
        task_function=_process_ai_insights_core,
        function_args=[redis, document_id, force],  # Pass force parameter to core function
        timeout=900,  # 15 minutes timeout
        progress_update_interval=5,
        should_update_metadata=True,
    )


async def _process_ai_insights_core(
    ctx_or_redis: Mapping[str, Any] | Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Core implementation of AI insights processing wrapped by the progress tracker.

    Args:
        ctx_or_redis: Either a worker context dictionary or a Redis client
        document_id: ID of the document
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results for all AI insights
    """
    # Extract Redis client from context if needed
    redis = ctx_or_redis
    if isinstance(ctx_or_redis, dict) and "redis" in ctx_or_redis:
        redis = ctx_or_redis["redis"]
    assert isinstance(redis, Redis), "Redis client not found in context"

    # Create task graph with a clear, unique context ID
    task_graph = TaskGraph(f"ai_insights_{document_id}")

    # Add tasks to the graph
    task_graph.add_task("tracked_page_insights", process_tracked_page_insights_core, redis, document_id)
    task_graph.add_task("competitor_insights", process_competitor_insights_core, redis, document_id)
    task_graph.add_task("performance_insights", process_performance_insights_core, redis, document_id)
    task_graph.add_task("update_metadata", update_ai_insights_metadata, document_id)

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
                errors.append({"task": task_name, "error": str(result), "timestamp": datetime.now(UTC).isoformat()})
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
            "total_tasks": len(task_graph.tasks),
        }

    except Exception as e:
        logger.error(f"Error in AI insights processing: {str(e)}")
        return {"status": "failed", "message": f"Error processing AI insights: {str(e)}", "error": str(e)}


async def process_tracked_page_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing tracked page insights.

    Args:
        redis: Redis client
        document_id: ID of the document

    Returns:
        dict[str, Any]: Results of tracked page insights
    """
    logger.info(f"Processing tracked page insights for document {document_id}")

    # Get tracked pages using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-tracked-page-insights")

    try:
        tracked_pages = await circuit_breaker.execute(_get_tracked_pages, document_id)

        if not tracked_pages:
            logger.warning(f"No tracked pages found for document {document_id}")
            return {"status": "no_tracked_pages", "document_id": document_id}

        # Define how to process an individual tracked page
        async def process_page(tracked_page: TrackedPage) -> Any:
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("tracked_page_insights", tracked_page.id)

            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                document_id=document_id,
                task_name=f"tracked_page_insights_{tracked_page.id}",
                job_func_name="generate_tracked_page_ai_insights",
                job_args={"tracked_page_id": tracked_page.id},
                timeout=WAIT_TIMEOUT,
            )

        # Process all tracked pages using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            document_id=document_id,
            task_name="tracked_page_insights",
            items=tracked_pages,
            process_item_func=process_page,
            concurrency_limit=3,
            item_name="tracked page",
        )

        # Format the results by tracked page ID
        formatted_results = {}

        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, Mapping) and "results" in results:
            # Get results from the nested dictionary
            formatted_results = results["results"]
        else:
            # Fallback to our original logic
            for i, tracked_page in enumerate(tracked_pages):
                try:
                    assert isinstance(results, Sequence), "If results is not a mapping, it should be a sequence"
                    if i < len(results):
                        formatted_results[f"page_{tracked_page.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for tracked page {tracked_page.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"page_{tracked_page.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "tracked_page_id": tracked_page.id,
                    }

        return {"status": "success", "results": formatted_results}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in tracked page insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def _get_tracked_pages(document_id: int) -> Sequence[TrackedPage]:
    """Get tracked pages for a document using optimized transaction pattern.

    Args:
        document_id: ID of the document

    Returns:
        list[TrackedPage]: list of tracked pages
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = select(TrackedPage).where(TrackedPage.document_id == document_id, TrackedPage.is_deleted == False)
            result = await session.execute(stmt)
            return result.scalars().all()


@observe(name="process_competitor_insights_core", as_type="span")
async def process_competitor_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing competitor insights.

    Args:
        redis: Redis client
        document_id: ID of the document

    Returns:
        dict[str, Any]: Results of competitor insights
    """
    logger.info(f"Processing competitor insights for document {document_id}")

    # Get competitors using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-competitor-insights")

    try:
        competitors = await circuit_breaker.execute(_get_competitors, document_id)

        if not competitors:
            logger.warning(f"No competitors found for brief {document_id}")
            return {"status": "no_competitors", "document_id": document_id}

        # Define how to process an individual competitor
        @observe(name="process_competitor", as_type="span")
        async def process_competitor(competitor: BriefCompetitor) -> Any:
            # Generate deterministic job ID
            job_id = get_deterministic_job_id("competitor_insights", competitor.id)

            # Execute the ARQ job with progress tracking
            return await execute_arq_job_with_progress(
                redis=redis,
                document_id=document_id,
                task_name=f"competitor_insights_{competitor.id}",
                job_func_name="generate_competitor_ai_insights",
                job_args={"brief_competitor_id": competitor.id},
                timeout=WAIT_TIMEOUT,
            )

        # Process all competitors using batch helper with concurrency control
        results = await execute_batch_tasks_with_progress(
            redis=redis,
            document_id=document_id,
            task_name="competitor_insights",
            items=competitors,
            process_item_func=process_competitor,
            concurrency_limit=3,
            item_name="competitor",
        )

        # Format the results by competitor ID
        formatted_results = {}

        # Check if results is a dictionary with a 'results' key (from execute_batch_tasks_with_progress)
        if isinstance(results, Mapping) and "results" in results:
            # Get results from the nested dictionary
            formatted_results = results["results"]
        else:
            # Fallback to our original logic
            for i, competitor in enumerate(competitors):
                try:
                    assert isinstance(results, Sequence), "If results is not a dict, it should be a sequence"
                    if i < len(results):
                        formatted_results[f"competitor_{competitor.id}"] = results[i]
                except (IndexError, KeyError, TypeError) as e:
                    logger.warning(f"Issue accessing result for competitor {competitor.id}: {str(e)}")
                    # Add empty result to avoid missing entries
                    formatted_results[f"competitor_{competitor.id}"] = {
                        "status": "error",
                        "message": f"Result not available: {str(e)}",
                        "competitor_id": competitor.id,
                    }

        return {"status": "success", "results": formatted_results}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in competitor insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def _get_competitors(document_id: int) -> Sequence[BriefCompetitor]:
    """Get competitors for a brief using optimized transaction pattern.

    Args:
        document_id: ID of the brief

    Returns:
        list[BriefCompetitor]: list of competitors
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = select(BriefCompetitor).where(
                BriefCompetitor.document_id == document_id, BriefCompetitor.is_deleted == False
            )
            result = await session.execute(stmt)
            return result.scalars().all()


async def process_performance_insights_core(redis: ArqRedis, document_id: int) -> dict[str, Any]:
    """Core implementation for processing performance insights.

    Args:
        redis: Redis client
        document_id: ID of the brief

    Returns:
        dict[str, Any]: Results of performance insights
    """
    logger.info(f"Processing performance insights for brief {document_id}")

    # Get performance metrics using optimized DB pattern and circuit breaker
    circuit_breaker = CircuitBreaker("db-performance-insights")

    try:
        metrics = await circuit_breaker.execute(_get_performance_metrics, document_id)

        if not metrics:
            logger.warning(f"No performance metrics found for brief {document_id}")
            return {"status": "no_metrics", "document_id": document_id}

        # Generate deterministic job ID
        job_id = get_deterministic_job_id("performance_insights", metrics.id)

        # Execute the ARQ job with progress tracking
        result = await execute_arq_job_with_progress(
            redis=redis,
            document_id=document_id,
            task_name=f"performance_insights_{metrics.id}",
            job_func_name="generate_performance_metrics_insights",
            job_args={"metrics_id": metrics.id},
            timeout=WAIT_TIMEOUT,
        )

        return {"status": "success", "result": result if result else {"status": "completed", "metrics_id": metrics.id}}

    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error in performance insights: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def _get_performance_metrics(document_id: int) -> PerformanceMetrics | None:
    """Get latest performance metrics for a brief using optimized transaction pattern.

    Args:
        document_id: ID of the brief

    Returns:
        Optional[PerformanceMetrics]: Latest performance metrics or None if not found
    """
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            stmt = (
                select(PerformanceMetrics)
                .join(TrackedPage)
                .where(TrackedPage.document_id == document_id)
                .order_by(PerformanceMetrics.date.desc())
                .limit(1)
            )
            result = await session.execute(stmt)
            return result.scalar_one_or_none()


async def update_ai_insights_metadata(
    document_id: int,
    tracked_page_insights: dict[str, Any] | None = None,
    competitor_insights: dict[str, Any] | None = None,
    performance_insights: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Update brief metadata with AI insights information.

    Args:
        document_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights

    Returns:
        dict[str, Any]: Updated metadata
    """
    logger.info(f"Updating AI insights metadata for brief {document_id}")

    # Default empty values if not provided
    tracked_page_insights = tracked_page_insights or {}
    competitor_insights = competitor_insights or {}
    performance_insights = performance_insights or {}

    # Create circuit breaker for database operations
    circuit_breaker = CircuitBreaker("db-metadata-update")

    try:
        return await circuit_breaker.execute(
            _update_brief_metadata, document_id, tracked_page_insights, competitor_insights, performance_insights
        )
    except Exception as e:
        error_type = type(e).__name__
        logger.error(f"Error updating brief metadata: {error_type}: {str(e)}")

        if "Circuit" in error_type or "Circuit" in str(e):
            return {"status": "error", "message": f"Database service unavailable: {str(e)}"}

        return {"status": "error", "message": str(e)}


async def _update_brief_metadata(
    document_id: int,
    tracked_page_insights: dict[str, Any],
    competitor_insights: dict[str, Any],
    performance_insights: dict[str, Any],
) -> dict[str, Any]:
    """Update brief metadata with AI insights information using optimized transaction pattern.

    Args:
        document_id: ID of the brief
        tracked_page_insights: Results of tracked page insights
        competitor_insights: Results of competitor insights
        performance_insights: Results of performance insights

    Returns:
        dict[str, Any]: Updated metadata
    """
    async with optimized_transaction_pattern() as session:
        # Step 1: Query with short transaction
        async with session.begin():
            brief = await session.get(Brief, document_id)
            if not brief:
                logger.error(f"Brief {document_id} not found when updating insights")
                return {"status": "error", "message": f"Brief {document_id} not found"}

        # Step 2: Prepare metadata
        existing_metadata = brief.analysis_metadata or {}

        # Count completed insights
        tracked_pages_count = len(tracked_page_insights.get("results", {}))
        competitors_count = len(competitor_insights.get("results", {}))
        performance_status = "completed" if performance_insights.get("status") == "success" else "failed"

        # Create summary
        insights_summary = {
            "tracked_pages": tracked_pages_count,
            "competitors": competitors_count,
            "performance": performance_status,
            "completed_at": datetime.now(UTC).isoformat(),
        }

        # Update metadata with insights summary
        metadata = {
            **existing_metadata,
            "ai_insights_completed_at": datetime.now(UTC).isoformat(),
            "ai_insights_summary": insights_summary,
        }

        # Step 3: Update with new transaction
        async with session.begin():
            brief = await session.get(Brief, document_id)
            if not brief:
                logger.error(f"Brief {document_id} not found when updating insights metadata")
                return {"status": "error", "message": f"Brief {document_id} not found"}

            brief.analysis_metadata = metadata

        return {"status": "success", "insights_summary": insights_summary}


async def get_keyword_placements(document_id: int, db: AsyncSession) -> list[dict[str, Any]]:
    """Get keyword placement suggestions for a brief.

    Args:
        document_id: ID of the brief
        db: Database session

    Returns:
        list of keyword placement suggestions
    """
    # Get keyword and heading data
    keyword_data, heading_data, _ = await fetch_keyword_and_heading_data(document_id)

    if not keyword_data:
        logger.warning(f"No keywords found for brief {document_id}")
        return []

    if not heading_data:
        logger.warning(f"No headings found for brief {document_id}")
        return []

    tracked_page_url, language, focus_keyword, focus_keyword_intents = (
        await fetch_document_basic_data(document_id, db)
    )

    # Get AI suggestions
    analyzer = KeywordPlacementAnalyzer()
    suggestions = await analyzer.analyze_keyword_placements(
        keyword_data,
        heading_data,
        tracked_page_url=tracked_page_url,
        language=language,
        focus_keyword=focus_keyword,
        focus_keyword_intents=focus_keyword_intents,
    )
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
    "analyze_and_create_keyword_placements_core": analyze_and_create_keyword_placements_core,
}
