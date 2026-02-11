import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.exceptions.generation_exceptions import GenerationFailedError
from src.app.core.protocols.document import (
    HasAnalysisMetadata,
    HasCompetitorOps,
    HasCountry,
    HasLanguage,
)
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.worker.constants import RETRY_DELAY, WAIT_TIMEOUT, queue_name
from src.app.core.worker.db import get_db_session
from src.app.core.worker.exceptions import ValidationError
from src.app.core.worker.utils import (
    get_deterministic_job_id,
    wait_for_job_with_timeout, enqueue_job_with_observability_meta,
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


async def _get_and_validate_document(
    session: AsyncSession, document_id: int
) -> Document:
    """Load document and validate required fields."""
    document = await session.get(Document, document_id)
    if not document:
        raise ValueError(f"Document with id {document_id} not found")

    if not (isinstance(document, HasLanguage) and isinstance(document, HasCountry)):
        raise ValueError(
            f"Document with id {document_id} does not support language and country requirement"
        )

    # Validate all required document fields
    validation_errors: list[str] = []
    if not document.focus_keyword or not document.focus_keyword.strip():
        validation_errors.append("focus_keyword is empty")
    if not document.country:
        validation_errors.append("country is not set")
    if not document.language:
        validation_errors.append("language is not set")

    if validation_errors:
        error_msg = (
            f"Document {document_id} validation failed: {', '.join(validation_errors)}"
        )
        logger.warning(error_msg)
        raise ValidationError(error_msg)

    assert document.focus_keyword is not None
    return document


def _build_serp_request(document: Document) -> SerpApiRequest:
    """Create SerpApiRequest from document."""
    assert document.focus_keyword is not None
    if not (isinstance(document, HasLanguage) and isinstance(document, HasCountry)):
        raise ValueError(
            f"Document with id {document.id} does not support language and country requirement"
        )
    return SerpApiRequest(
        query=document.focus_keyword,
        gl=document.country.value,
        hl=document.language.value,
        google_domain=SerpApiRequest.get_google_domain(document.country.value),
        location=SerpApiRequest.get_location(document.country.value),
    )


async def _get_tracked_page_url(session: AsyncSession, document_id: int) -> str | None:
    """Fetch tracked page URL for a document, if any."""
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
    return tracked_page.main_url if tracked_page else None


async def _fetch_serp_results(
    serp_service: SerpService,
    serp_request: SerpApiRequest,
    *,
    document_id: int,
    tracked_page_url: str | None,
    total_results: int = 200,
    page_size: int = 10,
) -> tuple[list[dict[str, Any]], int | None, str | None]:
    """Call SERP API and return organic results and tracked page position (if any)."""
    logger.info(
        f"Performing SERP search for document {document_id} "
        f"with query: {serp_request.query}"
    )

    base_request = serp_request.to_params()
    # always let fetch_serp_pages control paging
    base_request.pop("num", None)
    base_request.pop("start", None)

    organic_results, _ = await fetch_serp_pages(
        serp_service,
        base_request,
        total=total_results,
        page_size=page_size,
        tracked_page_url=tracked_page_url,
    )

    if not organic_results:
        logger.warning(f"No organic results found for document {document_id}")
        return [], None, tracked_page_url

    tracked_page_position: int | None = None
    if tracked_page_url:
        for i, result in enumerate(organic_results, start=1):
            result_url = result.get("link", "")
            # Handle minor URL variations
            if tracked_page_url in result_url or result_url in tracked_page_url:
                tracked_page_position = i
                logger.info(
                    f"Found tracked page {tracked_page_url} at position {i} in SERP results"
                )
                break

        if tracked_page_position is None:
            logger.info(
                f"Tracked page {tracked_page_url} not found in the top 100 SERP results"
            )
            # mirror previous behavior (101 used as sentinel > 100)
            tracked_page_position = 101

    return organic_results, tracked_page_position, tracked_page_url


async def _persist_serp_query_and_entries(
    session: AsyncSession,
    document: Document,
    organic_results: list[dict[str, Any]],
    *,
    tracked_page_position: int | None = None,
    tracked_page_url: str | None = None,
    max_results: int = 30,
) -> tuple[SerpQuery, list[dict[str, Any]], int]:
    """Persist SERP query and SERP entries, and update document analysis_metadata.

    Returns:
        (serp_query, top_organic_results, entries_created)
    """
    logger.info(
        f"Found {len(organic_results)} organic results for document {document.id}"
    )

    if not isinstance(document, HasLanguage) or not isinstance(document, HasCountry):
        raise ValueError(
            f"Document with id {document.id} does not support language and country requirement"
        )

    now = datetime.now(UTC)

    top_organic_results = organic_results[:max_results]

    serp_query = SerpQuery(
        document_id=document.id,
        query=document.focus_keyword,
        location=document.country.value,
        language=document.language.value,
        device="desktop",
        created_at=now,
        updated_at=now,
    )
    session.add(serp_query)
    await session.flush()
    logger.info(f"Created SERP query record for document {document.id}")

    entries_created = 0
    for i, result in enumerate(top_organic_results, start=1):
        result_url: str | None = result.get("link")
        if not result_url:
            logger.warning(
                f"Skipping SERP entry creation for document {document.id} at rank {i} due to missing URL"
            )
            continue
        serp_entry = SerpEntry(
            serp_query_id=serp_query.id,
            url=result_url,
            domain=extract_domain(result_url),
            rank=i,
            snippet=result.get("snippet") or None,
            title=result.get("title") or None,
            created_at=now,
            updated_at=now,
        )
        session.add(serp_entry)
        entries_created += 1
        logger.info(f"Created SERP entry for URL {result_url} at rank {i}")

    # Update document analysis metadata
    if isinstance(document, HasAnalysisMetadata):
        document.analysis_metadata = {
            **(document.analysis_metadata or {}),
            "serp_results": entries_created,
            "completed_at": now.isoformat(),
            "processing_time": (now - document.created_at).total_seconds(),
            "tracked_page_rank": tracked_page_position,
            "tracked_page_url": tracked_page_url,
            "serp_date": now.isoformat(),
        }

    return serp_query, top_organic_results, entries_created


async def persist_competitors(
    session: AsyncSession,
    document: Document,
    serp_results: list[dict[str, Any]],
    *,
    tracked_page_position: int | None,
    has_tracked_page: bool,
    max_competitors: int = 5,
) -> list[int]:
    """Persist competitors and attach them to the document.

    Args:
        serp_results: already truncated list of top SERP results
    """
    competitors_created: list[int] = []
    if not isinstance(document, HasCompetitorOps):
        logger.error(
            f"Document {document.id} does not support competitors; skipping competitor persistence"
        )
        raise ValueError(f"Document {document.id} does not support competitors")

    logger.info("Processing top 5 results as competitors")
    for i, result in enumerate(serp_results[:max_competitors], start=1):
        competitor_url = result.get("link")
        if not competitor_url:
            logger.warning(f"Missing URL in result {i} for document {document.id}")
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
                    f"Found {len(competitors)} entries for URL {competitor_url}. "
                    "Using most recent."
                )
            competitor = competitors[0]
        else:
            now = datetime.now(UTC)
            competitor = CompetitorPage(
                url=competitor_url,
                domain=extract_domain(competitor_url),
                is_active=True,
                page_metadata={
                    "title": result.get("title", ""),
                    "snippet": result.get("snippet", ""),
                    "position": i,
                },
                created_at=now,
                updated_at=now,
            )
            session.add(competitor)
            await session.flush()
            logger.info(f"Created new competitor page record for {competitor_url}")

        competitors_created.append(competitor.id)

        # Determine primary flag (same logic as before)
        if has_tracked_page and tracked_page_position is not None:
            is_primary = i <= min(tracked_page_position, 5)
        else:
            is_primary = i <= 10

        # Create relationship + update rank
        await document.add_competitor(
            competitor_page=competitor,
            is_primary=is_primary,  # Top 5 results higher than main url are primary competitors
            source="serp",
        )

        await document.update_competitor_rank(competitor.id, i)

    return competitors_created


@observe(
    name="serp_api_search",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def serp_api_search(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> str:
    """Search for SERP results for a document.

    Args:
        ctx: ARQ worker context
        document_id: ID of the document to search for
        force: If True, force reprocessing even if already done

    Returns:
        str: Result message
    """
    logger.info(f"Searching SERP API for document {document_id} with force={force}")

    try:
        async with get_db_session() as session:
            async with session.begin():  # Create a transaction context
                # 1) Load & validate document
                document = await _get_and_validate_document(session, document_id)

                # 2) Build request
                serp_request = _build_serp_request(document)

                # 3) Get tracked page (for full workflow mode)
                tracked_page_url = await _get_tracked_page_url(session, document_id)

                if not tracked_page_url:
                    # keep original logging behavior
                    logger.error(
                        f"tracked page url not found for document {document_id}"
                    )

                # 4) Fetch SERP results
                serp_service = SerpService(worker_ctx=ctx)
                try:
                    organic_results, tracked_page_position, tracked_page_url = (
                        await _fetch_serp_results(
                            serp_service,
                            serp_request,
                            document_id=document_id,
                            tracked_page_url=tracked_page_url,
                            total_results=200,
                            page_size=10,
                        )
                    )
                finally:
                    await serp_service.close()

                if not organic_results:
                    # Same behavior as before
                    return f"No organic results found for document {document_id}"

                # 5) Persist SERP query + entries
                serp_query, top_organic_results, entries_created = (
                    await _persist_serp_query_and_entries(
                        session,
                        document,
                        organic_results,
                        tracked_page_position=tracked_page_position,
                        tracked_page_url=tracked_page_url,
                        max_results=30,
                    )
                )

                # 6) Persist competitors (current flow)
                _ = await persist_competitors(
                    session,
                    document,
                    top_organic_results,
                    tracked_page_position=tracked_page_position,
                    has_tracked_page=tracked_page_url is not None,
                    max_competitors=5,
                )

                logger.info(
                    f"Successfully created {entries_created} SERP entries for document {document_id}"
                )
                return (
                    f"SERP search completed for Document ID: {document_id}. "
                    f"Created {entries_created} entries."
                )

    except Exception as e:
        if isinstance(e, Retry):
            raise
        logger.error(f"Error in SERP search for Document ID {document_id}: {str(e)}")
        raise


@observe(
    name="serp_api_search_on_demand",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def serp_api_search_on_demand(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> dict[str, Any]:
    """Search for SERP results for a document.

    Args:
        ctx: ARQ worker context
        document_id: ID of the document to search for
        force: If True, force reprocessing even if already done

    Returns:
        str: Result message
    """
    logger.info(f"Searching SERP API for document {document_id} with force={force}")

    try:
        async with get_db_session() as session:
            async with session.begin():  # Create a transaction context
                # 1) Load & validate document
                document = await _get_and_validate_document(session, document_id)

                # 2) Build request
                serp_request = _build_serp_request(document)

                # 3) Fetch SERP results
                serp_service = SerpService(worker_ctx=ctx)
                try:
                    organic_results, _, _ = await _fetch_serp_results(
                        serp_service,
                        serp_request,
                        document_id=document_id,
                        tracked_page_url=None,
                        total_results=50,
                        page_size=10,
                    )
                finally:
                    await serp_service.close()

                if not organic_results:
                    # Same behavior as before
                    return {
                        "status": "success",
                        "message": f"No organic results found for document {document_id}",
                    }

                # 4) Persist SERP query + entries
                _, _, entries_created = await _persist_serp_query_and_entries(
                    session,
                    document,
                    organic_results,
                    max_results=30,
                )

                logger.info(
                    f"Successfully created {entries_created} SERP entries for document {document_id}"
                )
                return {
                    "status": "success",
                    "message": f"Created {entries_created} entries.",
                }

    except Exception as e:
        if isinstance(e, Retry):
            raise
        logger.error(f"Error in SERP search for Document ID {document_id}: {str(e)}")
        return {
            "status": "error",
            "message": str(e),
        }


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

        job = await enqueue_job_with_observability_meta(
            redis,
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
