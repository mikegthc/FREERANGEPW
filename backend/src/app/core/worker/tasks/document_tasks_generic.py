from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, TypedDict

from loguru import logger
from redis.asyncio import Redis
from sqlalchemy import select

from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import safe_hmset
from src.app.core.worker.constants import queue_name
from src.app.models.enums import DocumentType
from src.app.models.seo import Brief, CompetitorAnalysis, Document, KeywordAnalysis


class DocumentContext(TypedDict, total=False):
    document_id: int
    document_type: DocumentType
    focus_keyword: str | None
    title: str | None
    tenant_id: int | None
    country: Any | None  # CountryEnum
    language: Any | None  # LanguageEnum


async def get_document_context(document_id: int) -> DocumentContext:
    """Load a minimal context for a generic document id."""
    async with optimized_transaction_pattern() as session:
        result = await session.execute(
            select(Document).where(
                Document.id == document_id, Document.is_deleted.is_(False)
            )
        )
        base: Document | None = result.scalar_one_or_none()
        if not base:
            raise ValueError(f"Document {document_id} not found")

        ctx: DocumentContext = {
            "document_id": base.id,
            "document_type": base.type,
            "focus_keyword": getattr(base, "focus_keyword", None),
            "title": getattr(base, "title", None),
            "tenant_id": getattr(base, "tenant_id", None),
            "country": getattr(base, "country", None),
            "language": getattr(base, "language", None),
        }
        return ctx


def build_task_key(doc_type: DocumentType, document_id: int, task_name: str) -> str:
    """Build a generic task key for Redis progress/status."""
    return f"task:{doc_type.value}_{document_id}:{task_name}"


async def process_keyword_extraction_generic(
    redis: Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Generic keyword extraction.

    - Brief: delegate to existing brief task flow (orchestrator handles it)
    - KeywordAnalysis: write minimal extraction result to analysis_metadata
    - CompetitorAnalysis: skip (not applicable)
    """
    ctx = await get_document_context(document_id)
    doc_type = ctx["document_type"]
    task_key = build_task_key(doc_type, document_id, "keyword_extraction")

    await safe_hmset(
        redis,
        task_key,
        {"status": "running", "started_at": datetime.now(UTC).isoformat()},
    )

    try:
        if doc_type == DocumentType.BRIEF:
            await safe_hmset(
                redis,
                task_key,
                {"status": "skipped", "reason": "handled_by_brief_flow"},
            )
            return {"status": "skipped", "handled_by": "brief_flow"}

        if doc_type == DocumentType.KEYWORD_ANALYSIS:
            focus_keyword = ctx.get("focus_keyword")
            if not focus_keyword:
                await safe_hmset(
                    redis, task_key, {"status": "skipped", "reason": "no_focus_keyword"}
                )
                return {"status": "skipped", "reason": "no_focus_keyword"}

            async with optimized_transaction_pattern() as session:
                ka = await session.get(KeywordAnalysis, document_id)
                if ka:
                    if not ka.analysis_metadata:
                        ka.analysis_metadata = {}
                    ka.analysis_metadata.setdefault("keyword_extraction", {})
                    ka.analysis_metadata["keyword_extraction"].update(
                        {
                            "focus_keyword": focus_keyword,
                            "extracted_keywords": [focus_keyword],  # minimal seed
                            "completed_at": datetime.now(UTC).isoformat(),
                        }
                    )
                    await session.commit()

            await safe_hmset(redis, task_key, {"status": "completed"})
            return {"status": "completed", "focus_keyword": focus_keyword}

        if doc_type == DocumentType.COMPETITOR_ANALYSIS:
            await safe_hmset(
                redis, task_key, {"status": "skipped", "reason": "not_applicable"}
            )
            return {"status": "skipped", "reason": "not_applicable"}

        await safe_hmset(
            redis, task_key, {"status": "skipped", "reason": "unknown_type"}
        )
        return {"status": "skipped", "reason": "unknown_type"}

    except Exception as e:
        await safe_hmset(redis, task_key, {"status": "failed", "error": str(e)})
        raise


async def process_serp_search_generic(
    redis: Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Generic SERP search for different document types.

    - Brief: handled by existing brief task
    - CompetitorAnalysis: use focus_keyword and store a minimal result in metadata
    - KeywordAnalysis: optional/skip by default
    """
    ctx = await get_document_context(document_id)
    doc_type = ctx["document_type"]
    task_key = build_task_key(doc_type, document_id, "serp_search")

    await safe_hmset(
        redis,
        task_key,
        {"status": "running", "started_at": datetime.now(UTC).isoformat()},
    )

    try:
        if doc_type == DocumentType.BRIEF:
            await safe_hmset(
                redis,
                task_key,
                {"status": "skipped", "reason": "handled_by_brief_flow"},
            )
            return {"status": "skipped", "handled_by": "brief_flow"}

        if doc_type == DocumentType.COMPETITOR_ANALYSIS:
            focus_keyword = ctx.get("focus_keyword")
            country = ctx.get("country")
            language = ctx.get("language")

            if not focus_keyword:
                await safe_hmset(
                    redis, task_key, {"status": "skipped", "reason": "no_focus_keyword"}
                )
                return {"status": "skipped", "reason": "no_focus_keyword"}

            try:
                # Use actual SERP search for CompetitorAnalysis
                from src.app.core.config import settings
                from src.app.services.serp_service import SerpService

                serp_service = SerpService(mock=settings.MOCK_API)

                # Perform SERP search with proper country/language
                from src.app.services.serp_service import SerpApiRequest

                country_code = country.value if country else "US"
                language_code = language.value if language else "en"

                search_request = SerpApiRequest(
                    query=focus_keyword,
                    gl=country_code.upper(),
                    hl=language_code.lower(),
                    location=SerpApiRequest.get_location(country_code),
                    google_domain=SerpApiRequest.get_google_domain(country_code),
                    num_results=10,  # Get top 10 results for competitor analysis
                )

                logger.info(
                    f"Performing SERP search for CompetitorAnalysis {document_id} with query: {focus_keyword}"
                )
                serp_response = await serp_service.search(search_request)

                # Extract organic results
                organic_results = serp_response.organic_results if serp_response else []

                # Store results in metadata
                async with optimized_transaction_pattern() as session:
                    ca = await session.get(CompetitorAnalysis, document_id)
                    if ca:
                        if not ca.analysis_metadata:
                            ca.analysis_metadata = {}

                        ca.analysis_metadata["serp_search"] = {
                            "query": focus_keyword,
                            "country": country.value if country else "us",
                            "language": language.value if language else "en",
                            "results": organic_results[:10],  # Store top 10 results
                            "total_results": len(organic_results),
                            "completed_at": datetime.now(UTC).isoformat(),
                        }
                        await session.commit()

                await safe_hmset(redis, task_key, {"status": "completed"})
                return {
                    "status": "completed",
                    "query": focus_keyword,
                    "results_count": len(organic_results),
                }

            except Exception as e:
                logger.error(
                    f"Error in SERP search for CompetitorAnalysis {document_id}: {e}"
                )
                # Fallback to minimal metadata storage
                async with optimized_transaction_pattern() as session:
                    ca = await session.get(CompetitorAnalysis, document_id)
                    if ca:
                        if not ca.analysis_metadata:
                            ca.analysis_metadata = {}
                        ca.analysis_metadata["serp_search"] = {
                            "query": focus_keyword,
                            "results": [],  # Empty results due to error
                            "error": str(e),
                            "completed_at": datetime.now(UTC).isoformat(),
                        }
                        await session.commit()

                await safe_hmset(
                    redis,
                    task_key,
                    {"status": "completed_with_errors", "error": str(e)},
                )
                return {
                    "status": "completed_with_errors",
                    "query": focus_keyword,
                    "error": str(e),
                }

        # KeywordAnalysis için default skip
        await safe_hmset(
            redis, task_key, {"status": "skipped", "reason": "not_required"}
        )
        return {"status": "skipped", "reason": "not_required"}

    except Exception as e:
        await safe_hmset(redis, task_key, {"status": "failed", "error": str(e)})
        raise


async def process_semrush_data_generic(
    redis: Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Generic SEMrush data step.

    - Brief: handled by brief flow
    - KeywordAnalysis: take keywords from extraction metadata/focus_keyword and store stub SEMrush data
    - CompetitorAnalysis: skip
    """
    ctx = await get_document_context(document_id)
    doc_type = ctx["document_type"]
    task_key = build_task_key(doc_type, document_id, "semrush_data")

    await safe_hmset(
        redis,
        task_key,
        {"status": "running", "started_at": datetime.now(UTC).isoformat()},
    )

    try:
        if doc_type == DocumentType.BRIEF:
            await safe_hmset(
                redis,
                task_key,
                {"status": "skipped", "reason": "handled_by_brief_flow"},
            )
            return {"status": "skipped", "handled_by": "brief_flow"}

        if doc_type == DocumentType.KEYWORD_ANALYSIS:
            keywords: list[str] = []
            focus_keyword = ctx.get("focus_keyword")

            # Pull from previous step if available
            async with optimized_transaction_pattern() as session:
                ka = await session.get(KeywordAnalysis, document_id)
                if ka and isinstance(ka.analysis_metadata, dict):
                    prev = ka.analysis_metadata.get("keyword_extraction", {})
                    if isinstance(prev, dict):
                        extracted = prev.get("extracted_keywords") or []
                        if isinstance(extracted, list):
                            keywords.extend([str(k) for k in extracted])
            if focus_keyword and focus_keyword not in keywords:
                keywords.append(focus_keyword)

            # Minimal SEMrush payload
            payload = {
                "keywords": keywords,
                "source": "generic_stub",
                "completed_at": datetime.now(UTC).isoformat(),
            }

            async with optimized_transaction_pattern() as session:
                ka = await session.get(KeywordAnalysis, document_id)
                if ka:
                    if not ka.analysis_metadata:
                        ka.analysis_metadata = {}
                    ka.analysis_metadata["semrush_data"] = payload
                    await session.commit()

            await safe_hmset(redis, task_key, {"status": "completed"})
            return {"status": "completed", "keywords": keywords}

        # CA: not applicable
        await safe_hmset(
            redis, task_key, {"status": "skipped", "reason": "not_applicable"}
        )
        return {"status": "skipped", "reason": "not_applicable"}

    except Exception as e:
        await safe_hmset(redis, task_key, {"status": "failed", "error": str(e)})
        raise


async def process_competitor_scraping_generic(
    redis: Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Generic competitor scraping step.

    - Brief: handled by brief flow
    - CompetitorAnalysis: use SERP results from metadata and store a summarized result
    - KeywordAnalysis: skip
    """
    ctx = await get_document_context(document_id)
    doc_type = ctx["document_type"]
    task_key = build_task_key(doc_type, document_id, "competitor_scraping")

    await safe_hmset(
        redis,
        task_key,
        {"status": "running", "started_at": datetime.now(UTC).isoformat()},
    )

    try:
        if doc_type == DocumentType.BRIEF:
            await safe_hmset(
                redis,
                task_key,
                {"status": "skipped", "reason": "handled_by_brief_flow"},
            )
            return {"status": "skipped", "handled_by": "brief_flow"}

        if doc_type == DocumentType.COMPETITOR_ANALYSIS:
            results_count = 0
            async with optimized_transaction_pattern() as session:
                ca = await session.get(CompetitorAnalysis, document_id)
                if ca:
                    if not ca.analysis_metadata:
                        ca.analysis_metadata = {}
                    serp: dict[str, Any] = {}
                    if isinstance(ca.analysis_metadata, dict):
                        serp = ca.analysis_metadata.get("serp_search", {}) or {}
                    results = serp.get("results") if isinstance(serp, dict) else []
                    if isinstance(results, list):
                        results_count = len(results)
                    ca.analysis_metadata["competitor_scraping"] = {
                        "processed_from_serp": bool(results_count),
                        "results_processed": results_count,
                        "completed_at": datetime.now(UTC).isoformat(),
                    }
                    await session.commit()

            await safe_hmset(redis, task_key, {"status": "completed"})
            return {"status": "completed", "results_processed": results_count}

        # KA: skip
        await safe_hmset(
            redis, task_key, {"status": "skipped", "reason": "not_applicable"}
        )
        return {"status": "skipped", "reason": "not_applicable"}

    except Exception as e:
        await safe_hmset(redis, task_key, {"status": "failed", "error": str(e)})
        raise


async def process_ai_insights_generic(
    redis: Redis, document_id: int, force: bool = False
) -> dict[str, Any]:
    """Generic AI insights writer.

    Brief için mevcut akış ayrı yürür. Diğer document türleri için analysis_metadata'ya yazar.
    """
    ctx = await get_document_context(document_id)
    doc_type = ctx["document_type"]
    task_key = build_task_key(doc_type, document_id, "ai_insights")

    await safe_hmset(
        redis,
        task_key,
        {"status": "running", "started_at": datetime.now(UTC).isoformat()},
    )

    try:
        if doc_type == DocumentType.BRIEF:
            await safe_hmset(
                redis,
                task_key,
                {"status": "skipped", "reason": "handled_by_brief_flow"},
            )
            return {"status": "skipped"}

        # Minimal generic insights
        payload = {
            "summary": f"Insights for {doc_type.value} '{ctx.get('title') or ''}'",
            "updated_at": datetime.now(UTC).isoformat(),
        }

        async with optimized_transaction_pattern() as session:
            doc: KeywordAnalysis | CompetitorAnalysis | None
            if doc_type == DocumentType.KEYWORD_ANALYSIS:
                doc = await session.get(KeywordAnalysis, document_id)
            elif doc_type == DocumentType.COMPETITOR_ANALYSIS:
                doc = await session.get(CompetitorAnalysis, document_id)
            else:
                doc = None

            if doc is not None:
                if not doc.analysis_metadata:
                    doc.analysis_metadata = {}
                doc.analysis_metadata["ai_insights"] = payload
                await session.commit()

        await safe_hmset(redis, task_key, {"status": "completed"})
        return {"status": "completed", "insights": payload}

    except Exception as e:
        await safe_hmset(redis, task_key, {"status": "failed", "error": str(e)})
        raise
