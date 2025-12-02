import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import select

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.protocols.document import HasAnalysisMetadata, HasCountry, HasLanguage
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.constants import RETRY_DELAY, WAIT_TIMEOUT, queue_name
from src.app.core.worker.db import get_db_session
from src.app.core.worker.exceptions import ValidationError
from src.app.core.worker.utils import (
    get_deterministic_job_id,
    wait_for_job_with_timeout,
)
from src.app.models.seo import (
    Brief,
    Document,
)
from src.app.models.serp import (
    CompetitorPage,
    SerpEntry,
    SerpQuery,
)
from src.app.models.tracked_page import TrackedPage
from src.app.services.serp_service import SerpApiRequest, SerpApiResponse, SerpService
from src.app.utils import extract_domain


async def fetch_serp_pages(
    serp_service: SerpService,
    base_request: dict,
    total: int = 50,
    page_size: int = 10,
    tracked_page_url: str | None = None,
) -> tuple[list[dict[str, Any]], list[SerpApiResponse]]:
    """Fetches up to `total` organic results by paging with `start` offsets of size `page_size`.

    Returns (merged_results: list[dict], raw_pages: list[SerpResponse]).
    """
    merged = []
    seen = set()  # de-dupe by link
    raw_pages = []

    for start in range(0, total, page_size):
        req = {**base_request, "num": page_size, "start": start}
        resp = await serp_service.search(req)
        raw_pages.append(resp)

        if resp.error:
            error_msg = f"SERPAPI error: {resp.error}"
            logger.error(error_msg)
            if "quota" in resp.error.lower():
                raise Exception(error_msg)
            raise Retry(RETRY_DELAY)

        if not resp.raw_data:
            raise ValueError(
                f"Invalid SERP API response at start={start}: missing raw_data"
            )

        organic = resp.organic_results or []
        if not organic:
            # No more organic results; stop early
            break

        # Merge while preserving page order & global rank
        found = False
        for item in organic:
            url = item.get("link") or ""
            if url and url not in seen:
                seen.add(url)
                merged.append(item)

            # Stop if we found the tracked page
            if url == tracked_page_url:
                logger.info(f"Found tracked page: {url}")
                found = True
                break

        if found:
            logger.info("Stopping further SERP fetches after finding tracked page")
            break

        # Stop if we've collected enough
        if len(merged) >= total:
            merged = merged[:total]
            break

    return merged, raw_pages


async def serp_api_search(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> str:
    """Search for SERP results for a brief.

    Args:
        ctx: ARQ worker context
        brief_id: ID of the brief to search for
        force: If True, force reprocessing even if already done

    Returns:
        str: Result message
    """
    logger.info(f"Searching SERP API for document {document_id} with force={force}")

    try:
        async with get_db_session() as session:
            async with session.begin():  # Create a transaction context
                # Get and validate document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if not (
                    isinstance(document, HasLanguage)
                    and isinstance(document, HasCountry)
                ):
                    raise ValueError(
                        f"Document with id {document_id} does not support language and country requirement"
                    )

                # Validate all required document fields
                validation_errors = []
                if not document.focus_keyword or not document.focus_keyword.strip():
                    validation_errors.append("focus_keyword is empty")
                if not document.country:
                    validation_errors.append("country is not set")
                if not document.language:
                    validation_errors.append("language is not set")

                if validation_errors:
                    error_msg = f"Document {document_id} validation failed: {', '.join(validation_errors)}"
                    logger.warning(error_msg)
                    raise ValidationError(error_msg)

                assert document.focus_keyword is not None

                # Create and validate SERP API request
                serp_request = SerpApiRequest(
                    query=document.focus_keyword,
                    gl=document.country.value,
                    hl=document.language.value,
                    google_domain=SerpApiRequest.get_google_domain(
                        document.country.value
                    ),
                    location=SerpApiRequest.get_location(document.country.value),
                )

                # Temporarily override the num_results to a higher value to find the tracked page
                # We'll still only process the top 5 as competitors
                serp_request_dict = serp_request.to_params()

                # Get the tracked page URL if available
                tracked_page_query = (
                    select(TrackedPage)
                    .where(
                        TrackedPage.document_id == document_id,
                        TrackedPage.is_deleted == False,
                    )
                    .limit(1)
                )
                tracked_page_result = await session.execute(tracked_page_query)
                tracked_page = tracked_page_result.scalar_one_or_none()
                tracked_page_url = tracked_page.main_url if tracked_page else None

                # Use SERP service for API call
                serp_service = SerpService(worker_ctx=ctx)
                try:
                    logger.info(
                        f"Performing SERP search for document {document_id} with query: {document.focus_keyword}"
                    )

                    base_request = serp_request_dict
                    base_request.pop("num", None)
                    base_request.pop("start", None)

                    # Pass the modified request dictionary with increased num_results
                    organic_results, _ = await fetch_serp_pages(
                        serp_service,
                        base_request,
                        total=200,
                        page_size=10,
                        tracked_page_url=tracked_page_url,
                    )
                    await serp_service.close()

                    # Get organic results with fallback
                    if not organic_results:
                        logger.warning(
                            f"No organic results found for document {document_id}"
                        )
                        return f"No organic results found for document {document_id}"

                    # Find the tracked page's position in the results if available
                    tracked_page_position = None
                    if tracked_page_url:
                        for i, result in enumerate(organic_results, start=1):
                            result_url = result.get("link", "")
                            # Check if the tracked page URL is in the result URL
                            # We use 'in' instead of exact match to handle variations like www vs non-www, trailing slashes, etc.
                            if tracked_page_url in result_url or result_url in tracked_page_url:
                                tracked_page_position = i
                                logger.info(f"Found tracked page {tracked_page_url} at position {i} in SERP results")
                                break

                        if tracked_page_position is None:
                            logger.info(
                                f"Tracked page {tracked_page_url} not found in the top 100 SERP results"
                            )
                            tracked_page_position = 101
                    else:
                        logger.error(
                            f"tracked page url not found for document {document_id}"
                        )
                    # Create records
                    logger.info(
                        f"Found {len(organic_results)} organic results for document {document_id}"
                    )

                    # process top 30 results for their snippets
                    top_organic_results = organic_results[:30]

                    # Create SERP query record
                    serp_query = SerpQuery(
                        document_id=document.id,
                        query=document.focus_keyword,
                        location=document.country.value,
                        language=document.language.value,
                        device="desktop",
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC),
                    )
                    session.add(serp_query)
                    await session.flush()
                    logger.info(f"Created SERP query record for document {document_id}")

                    entries_created = 0
                    competitors_created = []  # Track competitors that were created

                    # only process top 5 results as competitors
                    logger.info("Processing top 5 results as competitors")
                    for i, result in enumerate(top_organic_results[:5], start=1):
                        competitor_url = result.get("link")
                        if not competitor_url:
                            logger.warning(
                                f"Missing URL in result {i} for document {document_id}"
                            )
                            continue

                        # Efficient competitor lookup/creation
                        competitor_query = await session.execute(
                            select(CompetitorPage)
                            .where(CompetitorPage.url == competitor_url)
                            .order_by(CompetitorPage.created_at.desc())
                        )
                        competitors = competitor_query.scalars().all()

                        if competitors:
                            if len(competitors) > 1:
                                logger.warning(
                                    f"Found {len(competitors)} entries for URL {competitor_url}. Using most recent."
                                )
                            competitor = competitors[0]
                        else:
                            competitor = CompetitorPage(
                                url=competitor_url,
                                domain=extract_domain(competitor_url),
                                is_active=True,
                                page_metadata={
                                    "title": result.get("title", ""),
                                    "snippet": result.get("snippet", ""),
                                    "position": i,
                                },
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                            )
                            session.add(competitor)
                            await session.flush()
                            logger.info(f"Created new competitor page record for {competitor_url}")

                        # Add to created competitors list
                        competitors_created.append(competitor.id)

                        # Create BriefCompetitor relationship directly
                        await document.add_competitor(
                            competitor_page=competitor,
                            is_primary=(
                                (i <= min(tracked_page_position, 5))
                                if tracked_page
                                else i <= 10
                            ),  # Top 5 results higher than main url are primary competitors
                            source="serp",
                        )

                        # Update competitor rank
                        await document.update_competitor_rank(competitor.id, i)

                    # Create SERP entries for top organic results
                    for i, result in enumerate(top_organic_results, start=1):
                        result_url = result.get("link")
                        # Create SERP entry for historical tracking
                        serp_entry = SerpEntry(
                            serp_query_id=serp_query.id,
                            url=result_url,
                            domain=extract_domain(result_url),
                            rank=i,
                            snippet=result.get("snippet") or None,
                            title=result.get("title") or None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                        )
                        session.add(serp_entry)
                        entries_created += 1
                        logger.info(f"Created SERP entry for URL {result_url} at rank {i}")

                    # Update brief status to completed after SERP processing
                    if isinstance(document, HasAnalysisMetadata):
                        document.analysis_metadata = {
                            **(document.analysis_metadata or {}),
                            "serp_results": entries_created,
                            "completed_at": datetime.now(UTC).isoformat(),
                            "processing_time": (
                                datetime.now(UTC) - document.created_at
                            ).total_seconds(),
                            "tracked_page_rank": tracked_page_position,  # Store the tracked page's position
                            "tracked_page_url": tracked_page_url,  # Store the tracked page URL for reference
                            "serp_date": datetime.now(
                                UTC
                            ).isoformat(),  # Store the date of the SERP search
                        }

                    await session.commit()

                    # REMOVED: No longer queue competitor page scraping jobs here
                    # Let process_brief handle all job orchestration

                    logger.info(
                        f"Successfully created {entries_created} SERP entries for document {document_id}"
                    )
                    return f"SERP search completed for Document ID: {document_id}. Created {entries_created} entries."

                except Exception as e:
                    await serp_service.close()
                    if isinstance(e, Retry):
                        raise
                    logger.error(
                        f"Error in SERP search for Document ID {document_id}: {str(e)}"
                    )
                    raise

    except Exception as e:
        if isinstance(e, Retry):
            raise
        logger.error(f"Error in SERP search for Document ID {document_id}: {str(e)}")
        raise


@observe(name="process_serp_search_for_graph", as_type="span")
async def process_serp_search_for_graph(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process SERP search for a document using graph-based approach.

    Args:
        redis: Redis client
        document_id: ID of the document
        force: If True, will force reprocessing even if already done

    Returns:
        Dict[str, Any]: SERP search results
    """
    logger.info(f"Processing SERP search for document {document_id} with force={force}")

    # Generate a deterministic job ID
    job_id = get_deterministic_job_id("serp_search", document_id)

    # Enqueue job with circuit breaker protection
    try:
        # If force is true, check and delete existing job first
        if force:
            # Check if job result exists
            result_exists = await redis.exists(f"arq:result:{job_id}")
            if result_exists:
                logger.info(f"Force parameter used - removing existing job result for {job_id}")
                await redis.delete(f"arq:result:{job_id}")

            # Check if job is in progress
            job_exists = await redis.exists(f"arq:job:{job_id}")
            if job_exists:
                logger.info(f"Force parameter used - removing existing job for {job_id}")
                await redis.delete(f"arq:job:{job_id}")

        job = await redis.enqueue_job(
            "serp_api_search",
            document_id,
            force=force,  # Pass force parameter to the job
            _queue_name=queue_name,
            _job_id=job_id,
        )

        if job is None:
            logger.info(f"SERP search job for document {document_id} already in queue or running")
            return {"status": "job_already_in_queue", "document_id": document_id}

        # Wait for job with timeout
        result: dict[str, Any] = await wait_for_job_with_timeout(
            job, WAIT_TIMEOUT, {"status": "timeout", "document_id": document_id}
        )

        if isinstance(result, dict) and result.get("status", "") == "timeout":
            logger.error(f"SERP search job for document {document_id} timed out")
            raise GenerationFailedError(
                "SERP API is not available at the moment. Please try again later."
            )

        # Update brief metadata with SERP search status
        try:
            async with optimized_transaction_pattern() as session:
                # Step 1: Query brief with short transaction
                async with session.begin():
                    document = await session.get(Document, document_id)
                    if not document:
                        logger.error(
                            f"Document {document_id} not found when updating SERP status"
                        )
                        return result

                # Step 2: Prepare metadata (without holding locks)
                existing_metadata = {}
                if (
                    isinstance(document, HasAnalysisMetadata)
                    and document.analysis_metadata
                ):
                    if isinstance(document.analysis_metadata, dict):
                        existing_metadata = document.analysis_metadata
                    elif isinstance(document.analysis_metadata, str):
                        # Try to parse it as JSON if it's a string
                        try:
                            existing_metadata = json.loads(document.analysis_metadata)
                        except json.JSONDecodeError:
                            logger.error(
                                f"Failed to parse document_metadata as JSON: {document.analysis_metadata}"
                            )
                    else:
                        logger.error(
                            f"Unexpected document_metadata type: {type(document.analysis_metadata)}"
                        )

                metadata = {
                    **existing_metadata,
                    "serp_search_completed_at": datetime.now(UTC).isoformat(),
                    "serp_search_results": result
                    if isinstance(result, dict)
                    else {"status": "error", "message": str(result)},
                }

                if isinstance(result, dict) and "competitor_count" in result:
                    metadata["serp_search_competitor_count"] = result["competitor_count"]

                # Step 3: Update with new transaction
                async with session.begin():
                    brief = await session.get(Brief, document_id)
                    if brief:
                        brief.analysis_metadata = metadata
        except Exception as e:
            logger.error(f"Error updating brief metadata for SERP search: {str(e)}")

        return result

    except GenerationFailedError as e:
        logger.error(
            f"Generation failed during SERP search for document {document_id}: {str(e)}"
        )
        raise e
    except Exception as e:
        logger.error(f"Error in SERP search for document {document_id}: {str(e)}")
        return {"status": "error", "message": str(e), "document_id": document_id}
