"""Core keyword extraction functions.

This module contains the core extraction logic for extracting keywords from content.
"""

from collections.abc import MutableMapping
from typing import Any

from arq.worker import Retry
from loguru import logger

from src.app.core.config import settings
from src.app.core.worker.constants import MAX_KEYWORDS, RETRY_DELAY
from src.app.services.ai_service import KeywordExtractionRequest

from .ai_service import KeywordAIService


async def extract_keywords_from_content(
    content: str, focus_keyword: str, language: str, worker_ctx: MutableMapping[str, Any] | None = None
) -> list[str]:
    """Extract keywords from content with optimized error handling.

    Args:
        content: Markdown content to extract keywords from
        focus_keyword: Focus keyword to use for extraction
        language: Language of the content
        worker_ctx: Optional worker context for service sharing

    Returns:
        list[str]: Extracted keywords
    """
    # Initialize KeywordAIService with context
    keyword_service = KeywordAIService(worker_ctx=worker_ctx)

    # Check content size for potential timeout issues
    content_size = len(content)
    if content_size > 100000:  # 100KB of text is quite large
        # If not in production, then chop the content in half to prevent timeouts
        if not settings.ENVIRONMENT == "production":
            content = content[: content_size // 5]
            logger.warning("Content was chopped to 20% of its original size due to non-production environment")
        else:
            logger.warning(f"Very large content detected: {content_size} characters. This may cause timeouts.")

    # If content is empty or too short, return basic keywords
    if not content or len(content.strip()) < 20:
        logger.warning(
            f"Content appears to be empty or too short for meaningful keyword extraction: {len(content)} chars"
        )
        # Generate basic keywords from focus keyword
        return [
            focus_keyword.lower(),
        ]

    # Extract keywords with full error handling and timeout
    request = KeywordExtractionRequest(
        content=content,
        language=language,
        max_keywords=MAX_KEYWORDS,
        focus_keyword=focus_keyword,
    )

    # Make the API call using our service
    try:
        response = await keyword_service.extract_keywords(request)
    except Retry as retry_error:
        # If we get a retry exception, log appropriately but re-raise to let ARQ handle it
        try:
            defer_value = getattr(retry_error, "defer", None)
            if defer_value:
                logger.warning(
                    f"Timeout or rate limit encountered during keyword extraction. Retrying with {defer_value}s delay."
                )
            else:
                logger.warning(
                    "Timeout or rate limit encountered during keyword extraction. Retrying (no defer value)."
                )
        except Exception:
            logger.warning("Timeout or rate limit encountered during keyword extraction. Retrying.")
        raise  # Re-raise to let ARQ handle the retry

    # Check if the response contains an error
    if response.error:
        error_message = response.error if response.error and response.error.strip() else "Unknown AI API error"
        logger.error(f"Error extracting keywords: {error_message}")
        raise Exception(f"AI service error: {error_message}")

    # Validate we have at least some keywords
    if not response.keywords or len(response.keywords) < 2:  # Require at least 2 keywords
        logger.warning(f"AI returned too few keywords: {len(response.keywords) if response.keywords else 0}")
        if len(response.keywords or []) == 0:
            # If we got no keywords, generate some from focus keyword
            if focus_keyword:
                logger.info("Generating fallback keywords from focus keyword")
                return [
                    focus_keyword.lower(),
                    f"{focus_keyword} benefits".lower(),
                    f"{focus_keyword} types".lower(),
                    f"best {focus_keyword}".lower(),
                    f"{focus_keyword} examples".lower(),
                ]
            else:
                # If there's no focus keyword either, retry
                raise Retry(defer=RETRY_DELAY * 2)

    # Filter branded keywords
    filtered_keywords = []
    for kw in response.keywords:
        # Skip keywords that look like explanations
        if len(kw.split()) > 10 or len(kw) > 60:
            logger.warning(f"Skipping keyword that looks like an explanation: {kw}")
            continue

        # Normalize the keyword for comparison
        normalized_kw = kw.lower().strip()

        is_branded = False
        for branded_kw in settings.BRAND_NAMES:
            # Normalize brand name for comparison
            normalized_brand = branded_kw.lower().strip()

            # Check for exact match or if brand is contained within the keyword
            if normalized_brand == normalized_kw or normalized_brand in normalized_kw:
                logger.debug(f"Filtered out branded keyword: '{kw}' (matched with '{branded_kw}')")
                is_branded = True
                break

            # Check for word boundaries to avoid partial word matches
            if normalized_brand in normalized_kw.split():
                logger.debug(f"Filtered out branded keyword: '{kw}' (matched with '{branded_kw}' as a word)")
                is_branded = True
                break

        if not is_branded:
            filtered_keywords.append(kw)

    # Log how many keywords we filtered out
    branded_count = len(response.keywords) - len(filtered_keywords)
    if branded_count > 0:
        logger.info(f"Filtered out {branded_count} branded keywords out of {len(response.keywords)} total keywords")

    return filtered_keywords
