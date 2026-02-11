"""Keyword source functions.

This module contains functions for fetching keywords from various external sources including Google Autocomplete, Google
Ads, and AI-based generation.
"""

from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime
from typing import Any

from arq.connections import ArqRedis
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import func, select

from src.app.core.config import settings
from src.app.core.protocols.document import HasAnalysisMetadata, HasCountry, HasLanguage, HasUrl
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.core.worker.constants import RETRY_DELAY
from src.app.core.worker.utils import batch_insert_keywords
from src.app.models.seo import BriefKeyword, Document, Keyword
from src.app.services.ai_service import KeywordGenerationRequest
from src.app.services.google_ads_service import GoogleAdsService
from src.app.services.serp_service import SerpApiKeywordRequest

from .ai_service import KeywordAIService


@observe(
    name="get_google_autocomplete_suggestions",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_google_autocomplete_suggestions(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> list[int]:
    """Get keyword suggestions from Google Autocomplete.

    This function fetches autocomplete suggestions based on the focus keyword
    and adds them to the brief's keywords.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will fetch suggestions even if they already exist

    Returns:
        list[int]: list of created keyword IDs
    """
    logger.info(
        f"Getting autocomplete suggestions for document {document_id}, force={force}"
    )

    try:
        # Skip if suggestions already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.source == "google_autocomplete"
                    )
                    result_sc = await session.execute(stmt_sc)
                    suggestion_count = result_sc.scalar_one()

                    if suggestion_count > 0:
                        logger.info(
                            f"Autocomplete suggestions already exist for document {document_id}, skipping (use force=True to override)"
                        )
                        return []  # Return empty list to indicate skip

        async with optimized_transaction_pattern() as session:
            # Step 1: Get the document
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if (focus_keyword := document.focus_keyword) is None:
                    raise ValueError(
                        f"No focus keyword found for document {document_id}"
                    )

                if not (
                    isinstance(document, HasLanguage)
                    and isinstance(document, HasCountry)
                ):
                    raise ValueError(
                        f"Document with id {document_id} does not support language and country requirement"
                    )

                # Get SERP service
                service = ctx.get("serp_service")
                if not service:
                    raise ValueError("SERP service not available in worker context")

            # Step 2: Make API call outside transaction
            request = SerpApiKeywordRequest(
                query=focus_keyword,
                gl=document.country.value,
                hl=document.language.value,
                google_domain="google.com",
            )

            response = await service.get_google_autocomplete_suggestions(request)
            if response.error:
                logger.error(f"Error getting autocomplete suggestions: {response.error}")
                raise Exception(f"SERP API error: {response.error}")

            # Step 3: Store keywords in database
            keywords_to_store = []
            for keyword_data in response.keywords:
                keyword_text = keyword_data.strip().lower()

                # Skip if it's a branded keyword
                if any(brand.lower() in keyword_text for brand in settings.BRAND_NAMES):
                    continue

                keywords_to_store.append(keyword_text)

            # Use batch insertion for better performance
            if keywords_to_store:
                try:
                    keyword_ids = await batch_insert_keywords(
                        db=session,
                        keywords=keywords_to_store,
                        document_id=document_id,
                        language=document.language.value.lower(),
                        source="google_autocomplete",
                        ai_suggested=False,
                    )

                    logger.info(f"Successfully stored {len(keyword_ids)} Google Autocomplete suggestions")
                except Exception as e:
                    logger.error(f"Error storing autocomplete suggestions: {str(e)}")
                    keyword_ids = []
            else:
                keyword_ids = []

            # Step 4: Update document metadata
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "google_autocomplete_completed_at": datetime.now(
                            UTC
                        ).isoformat(),
                        "google_autocomplete_stats": {
                            "keywords_processed": len(response.keywords),
                            "keywords_stored": len(keyword_ids),
                        },
                    }

            logger.info(
                f"Successfully processed {len(keyword_ids)} autocomplete suggestions for document {document_id}"
            )
            return keyword_ids

    except Exception as e:
        logger.error(
            f"Error getting autocomplete suggestions for document {document_id}: {str(e)}"
        )

        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)

        raise


@observe(
    name="get_google_ads_keywords",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def get_google_ads_keywords(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> list[int]:
    """Get keyword suggestions from Google Ads.

    This function fetches autocomplete suggestions based on the focus keyword
    and adds them to the brief's keywords.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will fetch suggestions even if they already exist

    Returns:
        list[int]: list of created keyword IDs
    """
    logger.info(
        f"Getting Google Ads Keywords for document {document_id}, force={force}"
    )

    document: Document | None = None

    try:
        # Skip if suggestions already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.source == "google_ads"
                    )
                    result_sc = await session.execute(stmt_sc)
                    suggestion_count = result_sc.scalar_one()

                    if suggestion_count > 0:
                        logger.info(
                            f"Google Ads suggestions already exist for document {document_id}, skipping (use force=True to override)"
                        )
                        return []  # Return empty list to indicate skip

        async with optimized_transaction_pattern() as session:
            # Step 1: Get the brief
            document = await session.get(Document, document_id)
            if not document:
                raise ValueError(f"Document with id {document_id} not found")
            if not isinstance(document, HasLanguage) or not isinstance(
                document, HasCountry
            ):
                raise ValueError(
                    f"Document with id {document_id} does not have required attributes"
                )

            # Get Google Ads service
            service = ctx.get("google_ads_service")
            if not service:
                logger.warning("Google Ads service not available in worker context")
                logger.warning(f"context keys: {ctx.keys()}")
                service = GoogleAdsService()
                # raise ValueError("Google Ads service not available in worker context")

            # Step 2: Make API call outside transaction

            response = await service.get_keyword_ideas(
                customer_id=settings.GOOGLE_ADS_CUSTOMER_ID,
                language=document.language.value,
                keyword_texts=(
                    [document.focus_keyword] if document.focus_keyword else []
                ),
                page_url=(
                    await document.get_url() if isinstance(document, HasUrl) else None
                ),
                country_code=document.country.value,
            )

            # Step 3: Store keywords in database
            keywords_to_store = []
            total_count = 0
            for keyword_data in response:
                total_count += 1
                keyword_text = keyword_data.text.strip().lower()

                # Skip if it's a branded keyword
                if any(brand.lower() in keyword_text for brand in settings.BRAND_NAMES):
                    continue

                keywords_to_store.append(keyword_text)

            # Use batch insertion for better performance
            if keywords_to_store:
                try:
                    keyword_ids = await batch_insert_keywords(
                        db=session,
                        keywords=keywords_to_store,
                        document_id=document_id,
                        language=document.language.value.lower(),
                        source="google_ads",
                        ai_suggested=False,
                    )

                    logger.info(f"Successfully stored {len(keyword_ids)} Google Ads suggestions")
                except Exception as e:
                    logger.error(f"Error storing Google Ads suggestions: {str(e)}")
                    keyword_ids = []
            else:
                keyword_ids = []

            # Step 4: Update brief metadata
            await session.refresh(document)
            if document:
                document.analysis_metadata = {
                    **(document.analysis_metadata or {}),
                    "google_ads_completed_at": datetime.now(UTC).isoformat(),
                    "google_ads_stats": {
                        "keywords_processed": total_count,
                        "keywords_stored": len(keyword_ids),
                    },
                }

            await session.commit()

            logger.info(
                f"Successfully processed {len(keyword_ids)} Google Ads suggestions for document {document_id}"
            )
            return keyword_ids

    except Exception as e:
        logger.error(
            f"Error getting Google Ads suggestions for document {document_id}: {str(e)}"
        )
        if document:
            logger.error(f"Request: {document.focus_keyword}")
        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)

        raise


async def generate_keywords_from_seed(
    ctx: MutableMapping[str, Any],
    document_id: int,
    seed_keyword_id: int,
    force: bool = False,
) -> dict[str, Any]:
    """Generate keywords from a seed keyword using AI.

    This function uses the OpenAI API to generate semantically related keywords
    based on a seed keyword, and adds them to the brief.

    Args:
        ctx: Worker context
        document_id: ID of the document
        seed_keyword_id: ID of the seed keyword
        force: If True, will generate keywords even if they already exist

    Returns:
        dict[str, Any]: Results of the generation process
    """
    logger.info(
        f"Generating keywords from seed keyword {seed_keyword_id} for document {document_id}, force={force}"
    )

    # Initialize task status tracking
    redis = ctx.get("redis")
    assert isinstance(redis, ArqRedis), "Redis connection not found in context"
    task_key = f"task:document_{document_id}:seed_keywords"

    try:
        # Skip if seed generated keywords already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_aic = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.source == "ai_generated"
                    )
                    result_aic = await session.execute(stmt_aic)
                    generated_count = result_aic.scalar_one()

                    if generated_count > 0:
                        logger.info(
                            f"AI generated keywords already exist for document {document_id}, skipping (use force=True to override)"
                        )
                        return {"status": "skipped", "message": "AI generated keywords already exist"}

        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="seed_keywords"
            )

        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Get the seed keyword and document data
            document = None
            seed_keyword = None
            seed_keyword_text = None
            seed_keyword_intent = None

            async with session.begin():
                # Get the brief
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document {document_id} does not support language requirement"
                    )

                # Get the seed keyword
                stmt_bkt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id, BriefKeyword.id == seed_keyword_id)
                )
                result_bkt = await session.execute(stmt_bkt)
                row = result_bkt.one_or_none()

                if not row:
                    raise ValueError(
                        f"Seed keyword {seed_keyword_id} not found for document {document_id}"
                    )

                seed_keyword, seed_keyword_text = row
                seed_keyword_intent = seed_keyword.intent

                logger.info(f"Generating keywords from seed: '{seed_keyword_text}' with intent: {seed_keyword_intent}")

            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=20, task_name="seed_keywords"
                )

            # Step 2: Generate keywords using AI
            request = KeywordGenerationRequest(
                seed_keyword=seed_keyword_text,
                keyword_intent=seed_keyword_intent or "",
                language=document.language.value,
            )

            response = await ai_service.generate_keywords_from_seed(request)
            if response.error:
                logger.error(f"Error generating keywords: {response.error}")

                if redis:
                    await update_task_status(redis=redis, task_key=task_key, status="failed", error=response.error)

                return {"status": "error", "message": response.error}

            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=50,
                    task_name="seed_keywords",
                    metadata={"keyword_count": len(response.keywords)},
                )

            # Early return if no keywords generated
            if not response.keywords:
                logger.warning(f"No keywords generated from seed keyword {seed_keyword_id}")

                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="seed_keywords",
                        result="No keywords generated",
                    )

                return {"status": "warning", "message": "No keywords generated"}

            # Step 3: Store generated keywords in database
            keywords_to_store = [item["keyword"] for item in response.keywords]
            intents_map = {item["keyword"]: item["intent"] for item in response.keywords}

            # Use batch insertion
            keyword_ids = await batch_insert_keywords(
                db=session,
                keywords=keywords_to_store,
                document_id=document_id,
                language=document.language.value.lower(),
                source="ai_generated",
                ai_suggested=False,
            )

            # Update progress to 80%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=80,
                    task_name="seed_keywords",
                    metadata={"stored_count": len(keyword_ids)},
                )

            # Step 4: Update intents and metadata for each keyword
            if keyword_ids:
                # Get the keywords we just inserted to update their intents
                async with session.begin():
                    stmt_bkt = (
                        select(BriefKeyword, Keyword.keyword_text)
                        .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                        .where(BriefKeyword.document_id == document_id, BriefKeyword.keyword_id.in_(keyword_ids))
                    )
                    result_bkt = await session.execute(stmt_bkt)
                    keyword_rows = result_bkt.all()

                    # Update each keyword's intent and metadata
                    for brief_keyword, keyword_text in keyword_rows:
                        if keyword_text in intents_map:
                            brief_keyword.intent = intents_map[keyword_text]
                            brief_keyword.source = "ai_generated"
                            brief_keyword.updated_at = datetime.now(UTC)
                            session.add(brief_keyword)

            # Step 5: Update document metadata
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "seed_generation_completed_at": datetime.now(UTC).isoformat(),
                        "seed_generation_stats": {
                            "seed_keyword": seed_keyword_text,
                            "keywords_generated": len(response.keywords),
                            "keywords_stored": len(keyword_ids),
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="seed_keywords",
                    result=f"Generated {len(keyword_ids)} keywords",
                )

            logger.info(f"Successfully generated {len(keyword_ids)} keywords from seed keyword '{seed_keyword_text}'")
            return {
                "status": "success",
                "seed_keyword": seed_keyword_text,
                "keywords_generated": len(response.keywords),
                "keywords_stored": len(keyword_ids),
            }

    except Exception as e:
        error_msg = f"Error generating keywords from seed: {str(e)}"
        logger.error(error_msg)

        # Update task status
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Check if it's a retryable error
        if (
            hasattr(e, "defer")
            or "Retry" in str(type(e))
            or any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"])
        ):
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}
