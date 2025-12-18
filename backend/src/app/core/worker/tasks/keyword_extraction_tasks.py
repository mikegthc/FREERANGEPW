"""Keyword extraction tasks for the AI Marketing Suite.

These tasks handle the extraction, processing, and analysis of keywords from various sources like tracked pages,
competitor content, etc.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from json import JSONDecodeError
from typing import Any, cast

import numpy as np
from arq.connections import ArqRedis
from arq.jobs import Job
from arq.worker import Retry
from langfuse import observe
from loguru import logger
from sqlalchemy import Row, Table, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from src.app.core.config import settings
from src.app.core.protocols.document import (
    HasAnalysisMetadata,
    HasCountry,
    HasLanguage,
    HasUrl,
)
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.utils.db_optimization import bulk_insert_with_conflict_handling, optimized_transaction_pattern
from src.app.core.utils.redis_helpers import (
    is_valid_key_type,
    safe_hgetall,
    update_task_status,
)

# Import task helpers including the update_brief_metadata function
from src.app.core.utils.task_helpers import (
    update_brief_metadata,
)
from src.app.core.worker.constants import HTTP_TIMEOUT, MAX_KEYWORDS, RETRY_DELAY, queue_name
from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import (
    batch_insert_keywords,
    batch_process_with_semaphore,
    get_batch_job_results,
    get_deterministic_job_id,
    get_job_status_safely,
    get_tracked_pages,
    wait_for_job_with_timeout,
)
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    Document,
    Keyword,
    PageSnapshot,
    SnapshotHeading,
)

# Import CompetitorSnapshot and related models from the correct module
# Import CompetitorSnapshot and related models from the correct module
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpEntry,
    SerpQuery,
)
from src.app.models.tracked_page import TrackedPage
from src.app.services.ai_service import (
    AIService,
    KeywordEmbeddingRequest,
    KeywordEmbeddingResponse,
    KeywordExtractionRequest,
    KeywordExtractionResponse,
    KeywordGenerationRequest,
    KeywordGenerationResponse,
    KeywordIntentRequest,
    KeywordIntentResponse,
)
from src.app.services.google_ads_service import GoogleAdsService
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    build_keyword_batches_with_mapping,
)
from src.app.services.serp_service import SerpApiKeywordRequest

# We'll implement the following sections:
# 1. KeywordAIService class for AI operations
# 2. Core extraction functions
# 3. Storage and processing functions
# 4. Graph-compatible workflow functions
# 5. Unified entry points


class KeywordAIService:
    """Service for handling keyword-related AI operations directly in the keyword tasks module."""

    def __init__(self, worker_ctx: MutableMapping[str, Any] | None = None) -> None:
        """Initialize the service with proper error handling and circuit breaker.

        Args:
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.worker_ctx = worker_ctx
        self.mock = settings.MOCK_API
        self.api_key = settings.OPENAI_API_KEY

        # Get or create AI service from worker context with circuit breaker
        self._ai_service_tmp: AIService | None = (
            worker_ctx.get("ai_service") if worker_ctx else None
        )

        if not self._ai_service_tmp:
            # Create a dedicated circuit breaker for keyword extraction
            extraction_circuit = worker_ctx.get("keyword_extraction_circuit") if worker_ctx else None
            if not extraction_circuit:
                extraction_circuit = CircuitBreaker(
                    name="openai-keyword-extraction",
                    failure_threshold=5,
                    recovery_timeout=30,
                    timeout=HTTP_TIMEOUT * 2,  # Longer timeout for extractions
                )
                if worker_ctx:
                    worker_ctx["keyword_extraction_circuit"] = extraction_circuit

            # Create a general AI circuit breaker
            general_circuit = worker_ctx.get("ai_circuit") if worker_ctx else None
            if not general_circuit:
                general_circuit = CircuitBreaker(
                    name="openai-general", failure_threshold=5, recovery_timeout=30, timeout=HTTP_TIMEOUT
                )
                if worker_ctx:
                    worker_ctx["ai_circuit"] = general_circuit

            # Initialize AI service with circuit breakers
            self._ai_service = AIService(api_key=self.api_key, mock=self.mock, worker_ctx=worker_ctx)

            # Store in worker context for reuse
            if worker_ctx:
                worker_ctx["ai_service"] = self._ai_service
        assert self._ai_service_tmp is not None, "AI service failed to initialize"
        self._ai_service = self._ai_service_tmp

    def _get_mock_keywords(self, request: KeywordExtractionRequest) -> KeywordExtractionResponse:
        """Generate mock keywords for testing.

        Args:
            request: Keyword extraction request

        Returns:
            KeywordExtractionResponse with mock data
        """
        mock_keywords = ["mock keyword 1", "mock keyword 2", "mock keyword 3"]

        if request.focus_keyword:
            mock_keywords.append(request.focus_keyword)

        return KeywordExtractionResponse(keywords=mock_keywords)

    def _get_mock_generation(self, request: KeywordGenerationRequest) -> KeywordGenerationResponse:
        """Generate mock generation for testing.

        Args:
            request: Keyword generation request

        Returns:
            KeywordGenerationResponse with mock data
        """
        return KeywordGenerationResponse(
            keywords=[
                {"keyword": "mock_generated_kw1", "intent": "1"},
                {"keyword": "mock_generated_kw2", "intent": "2"},
            ],
            error=None,
        )

    def _get_mock_intents(self, request: KeywordIntentRequest) -> KeywordIntentResponse:
        """Generate mock intents for testing.

        Args:
            request: Keyword intent request

        Returns:
            KeywordIntentResponse with mock data
        """
        return KeywordIntentResponse(intents=["1"] * len(request.keywords))

    def _get_mock_embeddings(self, request: KeywordEmbeddingRequest) -> KeywordEmbeddingResponse:
        """Generate mock embeddings for testing.

        Args:
            request: Keyword embedding request

        Returns:
            KeywordEmbeddingResponse with mock data
        """
        return KeywordEmbeddingResponse(similarity_scores=np.random.uniform(0, 1, len(request.keywords)).tolist())

    @observe(name="extract_keywords", as_type="generation")
    async def extract_keywords(self, request: KeywordExtractionRequest) -> KeywordExtractionResponse:
        """Extract keywords from content using OpenAI with proper circuit breaking and error handling.

        Args:
            request: Keyword extraction request

        Returns:
            KeywordExtractionResponse with extracted keywords or error

        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}extracting keywords from content")

            if self.mock:
                return self._get_mock_keywords(request)

            # Prepare the prompt
            prompt = f"""
                You are an experienced SEO manager at Allianz tasked with optimizing content for a specific focus keyword. Your goal is to analyze website
                content, extract relevant keywords, enrich the keyword list, and filter out branded or trademark keywords such as the ones you will be given.

                Here is the website content (in markdown format):


                <content>
                {request.content}
                </content>

                Here are the key details for this task:

                Focus Keyword: <focus_keyword>{request.focus_keyword}</focus_keyword>
                Document Language: <language>{request.language}</language>
                Seed List of Branded Keywords: <branded>{settings.BRAND_NAMES}</branded>
                Please follow these steps to complete the task:

                1. Read and Understand the Article:
                    - Carefully read the entire article to understand its core
                    topics and main ideas.

                2. Extract Keywords:
                    - Identify relevant long-tail and short-tail keywords directly mentioned on the page (e.g., headings, subheadings, body text, metadata, and alt tags).
                    - Avoid common stop words like 'the,' 'and,' or 'with.' or similiar in the language or country provided to you.
                    - Focus on terms that accurately reflect the key concepts discussed.
                    - Exclude overly generic terms unless they are critical to the topic.

                3. Enrich the Keyword List:
                    - Use context and semantic relationships to generate related keywords (e.g., synonyms, alternative phrasing, and user intent).
                    - Prioritize long-tail phrases when they better capture core ideas (e.g., 'benefits of electric vehicles' instead of 'electric vehicles').
                    - Expand the list with relevant terms that users might search for when looking for content like this.
                    - For each extracted keyword, note synonyms, alternative phrasings, and related terms.

                4. Output Formatting (CRITICAL - FOLLOW EXACTLY):
                    - ONLY return a list of keywords, one per line, with NO additional text.
                    - DO NOT include any explanations, introductions, conclusions, or headers.
                    - DO NOT include phrases like "here are some keywords" or "based on the content".
                    - DO NOT write sentences explaining that you couldn't access content or explaining your reasoning.
                    - DO NOT write sentences AT ALL - ONLY keywords, one per line.
                    - DO NOT include numbers, bullet points, or additional characters before the keywords.
                    - DO NOT format the output in any way other than one keyword per line.
                    - If the content appears to be empty, corrupted, or meaningless, return a small set of generic keywords related to the focus keyword.
                    - NEVER explain what you're doing or why you're doing it.

                Output example (FOLLOW THIS EXACTLY):
                keyword one
                keyword two
                keyword phrase three
                another keyword"""

            # Make API call using the extraction circuit breaker for better timeout handling
            try:
                # Use the extraction-specific circuit breaker with longer timeout
                completion = await self._ai_service.create_chat_completion(
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.3,  # Lower temperature for more focused results
                    use_extraction_circuit=True,
                )
            except Exception as e:
                error_str = str(e).lower()
                # Enhanced logging for OpenAI errors
                logger.error(f"OpenAI API error details: {type(e).__name__}: {str(e)}")

                if not error_str or error_str.strip() == "":
                    logger.warning("Empty error message from OpenAI API, treating as a service availability issue")
                    raise Retry(defer=RETRY_DELAY * 2)

                if "rate limit" in error_str or "quota" in error_str:
                    logger.warning(f"Rate limit or quota error: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                elif "timeout" in error_str or "timed out" in error_str:
                    logger.warning(f"OpenAI API timeout error: {str(e)}. Retrying with exponential backoff.")
                    # Use a longer delay for timeouts to give the API more time to recover
                    raise Retry(defer=RETRY_DELAY * 2)
                else:
                    logger.error(f"Unexpected OpenAI API error: {str(e)}")
                    # Check if it might be a retryable error by looking for keywords
                    if any(
                        term in error_str
                        for term in [
                            "connection",
                            "network",
                            "server",
                            "unavailable",
                            "overloaded",
                            "busy",
                            "retry",
                            "capacity",
                        ]
                    ):
                        logger.warning(f"Treating as retryable error: {error_str}")
                        raise Retry(defer=RETRY_DELAY * 1.5)
                    raise

            # Extract the keywords from the response with improved validation
            try:
                results = completion.choices[0].message.content

                # Check for signs of LLM "talking" instead of listing keywords
                explanation_phrases = [
                    "i'm unable to",
                    "i can't",
                    "i don't",
                    "i cannot",
                    "there is no",
                    "here are",
                    "based on",
                    "sorry",
                    "unable to access",
                    "could not access",
                    "as requested",
                    "here is a list",
                    "i've extracted",
                    "i have extracted",
                ]

                # Check if the response looks like prose/explanation rather than keywords
                if any(phrase in results.lower() for phrase in explanation_phrases):
                    logger.warning(f"LLM appears to be 'talking' instead of listing keywords: {results[:100]}...")
                    if request.focus_keyword:
                        # Generate fallback keywords based on focus keyword
                        logger.info("Using focus keyword to generate fallback keywords")
                        # Use the fallback strategy - just return variations of the focus keyword
                        fallback_keywords = [
                            request.focus_keyword.lower(),
                            f"{request.focus_keyword} benefits".lower(),
                            f"{request.focus_keyword} types".lower(),
                            f"best {request.focus_keyword}".lower(),
                            f"{request.focus_keyword} examples".lower(),
                        ]
                        return KeywordExtractionResponse(keywords=fallback_keywords)
                    else:
                        # If even the focus keyword is missing, this is a serious issue
                        logger.error("Cannot extract keywords and no focus keyword available for fallback")
                        raise Retry(defer=RETRY_DELAY * 2)

                # Normal parsing - one keyword per line
                keywords = [kw.strip().lower() for kw in results.split("\n") if kw.strip()]

                # Additional validation for keywords
                # Remove keywords that are too long (likely sentences/explanations)
                max_keyword_length = 60  # Most keywords aren't longer than 60 chars
                filtered_keywords = [kw for kw in keywords if len(kw) <= max_keyword_length]

                # Check if we filtered out too many keywords
                if len(keywords) > 0 and len(filtered_keywords) < len(keywords) * 0.5:
                    logger.warning(
                        f"Filtered out {len(keywords) - len(filtered_keywords)} keywords that look like sentences"
                    )

                # If we have too few keywords after filtering, try again
                if len(filtered_keywords) < 2:
                    logger.warning(f"Too few valid keywords after filtering: {filtered_keywords}")
                    if request.focus_keyword:
                        # Fall back to variations of the focus keyword
                        fallback_keywords = [
                            request.focus_keyword.lower(),
                            f"{request.focus_keyword} benefits".lower(),
                            f"best {request.focus_keyword}".lower(),
                            f"{request.focus_keyword} examples".lower(),
                        ]
                        return KeywordExtractionResponse(keywords=fallback_keywords)
                    else:
                        # If all else fails, retry
                        raise Retry(defer=RETRY_DELAY * 2)

                logger.info(f"Successfully extracted {len(filtered_keywords)} keywords")
                return KeywordExtractionResponse(keywords=filtered_keywords)
            except (KeyError, json.JSONDecodeError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordExtractionResponse(keywords=[], error=f"Failed to parse AI response: {str(e)}")

        except Retry:
            raise
        except Exception as e:
            # More detailed error message with error type
            error_msg = f"OpenAI API error: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)

            # Check for empty error message
            if not str(e) or str(e).strip() == "":
                logger.warning("Empty error string detected, treating as temporary service issue")
                raise Retry(defer=RETRY_DELAY * 2)

            # Check for various timeout and network related errors that should be retried
            error_str = str(e).lower()
            if any(
                term in error_str
                for term in [
                    "rate",
                    "timeout",
                    "timed out",
                    "connection",
                    "network",
                    "server",
                    "unavailable",
                    "overloaded",
                    "busy",
                    "retry",
                    "limit",
                    "quota",
                    "capacity",
                ]
            ):
                logger.warning(f"Retryable error detected: {error_str}")
                # Use exponential backoff for network issues
                raise Retry(defer=RETRY_DELAY * 2)

            # For other errors, just return the error in the response
            return KeywordExtractionResponse(keywords=[], error=error_msg)

    @observe(name="generate_keywords_from_seed", as_type="generation")
    async def generate_keywords_from_seed(self, request: KeywordGenerationRequest) -> KeywordGenerationResponse:
        """Generate keywords from a seed keyword with proper circuit breaking and error handling.

        Args:
            request: Keyword generation request

        Returns:
            KeywordGenerationResponse with generated keywords or error

        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}generating keywords from seed: {request.seed_keyword}")

            if self.mock:
                return self._get_mock_generation(request)

            prompt1 = f"""You are an SEO expert tasked with generating keyword variations from a seed keyword.
                Your goal is to generate relevant and semantically related keywords that align with the given intent.

                Seed Keyword: {request.seed_keyword}
                Target Intent: {request.keyword_intent}
                Language: {request.language}

                Please generate a list of keywords that:
                1. Are semantically related to the seed keyword
                2. Match the target intent
                3. Are relevant for SEO purposes
                4. Are formatted as: keyword, intent

                Example output:
                seed keyword benefits, 1
                best seed keyword options, 2
                seed keyword types, 1
                """

            prompt2 = f"""You are an SEO expert tasked with generating keyword variations from a seed keyword.
                Your goal is to generate relevant and semantically related keywords without considering intent.

                Seed Keyword: {request.seed_keyword}
                Language: {request.language}

                Please generate a list of keywords that:
                1. Are semantically related to the seed keyword
                2. Are relevant for SEO purposes
                3. Are formatted as: keyword, intent

                Example output:
                seed keyword benefits, 1
                best seed keyword options, 2
                seed keyword types, 1
                """

            outputs = []
            for prompt in [prompt1, prompt2]:
                # Make API call using the general circuit breaker
                try:
                    completion = await self._ai_service.create_chat_completion(
                        messages=[{"role": "system", "content": prompt}],
                        temperature=1,  # Higher temperature for more variety
                        use_extraction_circuit=False,  # Use general circuit for this task
                    )
                    outputs.append(completion.choices[0].message.content.split("\n"))
                except Exception as e:
                    if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                        logger.warning(f"Rate limit or quota error: {str(e)}")
                        raise Retry(defer=RETRY_DELAY)
                    raise

            # Extract the JSON string from the response
            try:
                keywords = [
                    {"keyword": kw.split(",")[0].strip(), "intent": "".join([r.strip() for r in kw.split(",")[1:]])}
                    for kw in outputs[0]
                    if "," in kw
                ]
                return KeywordGenerationResponse(keywords=keywords)
            except (IndexError, ValueError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordGenerationResponse(keywords=[], error=f"Failed to parse AI response: {str(e)}")

        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)

            # Check for various timeout and network related errors that should be retried
            error_str = str(e).lower()
            if any(
                term in error_str
                for term in [
                    "rate",
                    "timeout",
                    "timed out",
                    "connection",
                    "network",
                    "server",
                    "unavailable",
                    "overloaded",
                    "busy",
                    "retry",
                    "limit",
                    "quota",
                    "capacity",
                ]
            ):
                logger.warning(f"Retryable error detected: {error_str}")
                # Use exponential backoff for network issues
                raise Retry(defer=RETRY_DELAY * 2)

            # For other errors, just return the error in the response
            return KeywordGenerationResponse(keywords=[], error=error_msg)

    @observe(name="get_keyword_intents", as_type="generation")
    async def get_keyword_intents(self, request: KeywordIntentRequest) -> KeywordIntentResponse:
        """Get keyword intents using OpenAI with proper circuit breaking and error handling.

        Args:
            request: Keyword intent request

        Returns:
            KeywordIntentResponse with intents or error

        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.debug(f"{'Mock ' if self.mock else ''}getting keyword intents for {len(request.keywords)} keywords")

            if self.mock:
                return self._get_mock_intents(request)
            prompt = r"""You are an expert SEO manager tasked with improving Allianz's website pages.
You are given a list of search keywords in {Language}.

Your task:

1. Determine the search intent(s) for each keyword.
2. Use the following numeric labels (instead of full names):

   * Informational: `0`
   * Navigational: `1`
   * Commercial: `2`
   * Transactional: `3`
3. A keyword can have more than one intent.
4. Never change the keyword text in the output:

   * Do not translate, fix spelling, or change casing.
   * Keep the keyword exactly as provided, including spaces and special characters.

### Output requirements

* Return **only valid JSON**.
* The JSON must be an **array of objects**.
* Each object must contain:

  * `"keyword"`: the keyword string exactly as in the input.
  * `"intents"`: an array of one or more intent numbers (`0`, `1`, `2`, `3`).

### JSON Schema for the output

Your output **must** conform to the following JSON Schema:

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "title": "KeywordIntentList",
  "type": "array",
  "items": {
    "type": "object",
    "required": ["keyword", "intents"],
    "properties": {
      "keyword": {
        "type": "string",
        "description": "The original keyword exactly as provided in the input. Must not be modified, translated, or corrected."
      },
      "intents": {
        "type": "array",
        "description": "List of search intent labels for this keyword.",
        "items": {
          "type": "integer",
          "enum": [0, 1, 2, 3],
          "description": "0=Informational, 1=Navigational, 2=Commercial, 3=Transactional"
        },
        "minItems": 1,
        "uniqueItems": true
      }
    },
    "additionalProperties": false
  }
}
```

### Example

**Example input:**

etf kosten beispiele
etf sparplan rechner mit prognose

**Example output:**

```json
[
  {
    "keyword": "etf kosten beispiele",
    "intents": [2]
  },
  {
    "keyword": "etf sparplan rechner mit prognose",
    "intents": [2, 3]
  }
]
```

Now analyze the following keywords and respond **only** with JSON that conforms to the schema above:

<keywords>
{Keywords}
</keywords>
""".replace(
                "{Keywords}", "\n".join(request.keywords)
            ).replace(
                "{Language}", request.language
            )

            # Ensure AI service is initialized
            assert self._ai_service is not None, "AI service not initialized properly"
            # Make API call using circuit breaker
            try:
                response = await self._ai_service.create_chat_completion(
                    messages=[{"role": "system", "content": prompt}],
                    temperature=0.3,  # Lower temperature for consistent results
                )

            except Exception as e:
                error_msg = f"OpenAI API error: {str(e)}"
                logger.error(error_msg)
                if "rate" in str(e).lower() or "timeout" in str(e).lower():
                    raise Retry(defer=RETRY_DELAY)
                return KeywordIntentResponse(intents=[], error=error_msg)
            try:
                if (content := response.choices[0].message.content) is None:
                    logger.warning("Received empty response from OpenAI for keyword intents")
                    return KeywordIntentResponse(intents=[], error="Empty response from AI")
                if content.startswith("```") and content.endswith("```"):
                    # Strip code block markers if present
                    content = "\n".join(content.split("\n")[1:-1])
                intents = json.loads(content)
                return KeywordIntentResponse(intents=intents)
            except (IndexError, ValueError, JSONDecodeError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordIntentResponse(intents=[], error=f"Failed to parse AI response: {str(e)}")
        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)
            if "rate" in str(e).lower() or "timeout" in str(e).lower():
                raise Retry(defer=RETRY_DELAY)
            return KeywordIntentResponse(intents=[], error=error_msg)

    async def get_keyword_embeddings(self, request: KeywordEmbeddingRequest) -> KeywordEmbeddingResponse:
        """Get keyword embeddings using OpenAI with proper circuit breaking and error handling.

        Args:
            request: Keyword embedding request

        Returns:
            KeywordEmbeddingResponse with embeddings or error

        Raises:
            Retry: When a retryable error occurs
        """
        if self.mock:
            return self._get_mock_embeddings(request)
        assert isinstance(self._ai_service, AIService), "AI service not initialized properly"
        try:
            # Get embedding for focus keyword
            try:
                response = await self._ai_service.create_embedding(
                    input_text=request.focus_keyword, model=settings.OPENAI_EMBEDDING_MODEL
                )
                focus_keyword_embedding = response.data[0].embedding
            except Exception as e:
                error_str = str(e).lower()
                if any(term in error_str for term in ["timeout", "rate limit", "quota", "capacity"]):
                    logger.warning(f"Retryable error in focus keyword embedding: {error_str}")
                    raise Retry(defer=RETRY_DELAY * 2)
                raise

            # Process keyword batches
            batch_size = 500  # OpenAI's recommended batch size
            similarity_scores = []
            for i in range(0, len(request.keywords), batch_size):
                batch = request.keywords[i : i + batch_size]
                try:
                    response = await self._ai_service.create_embedding(
                        input_text=batch, model=settings.OPENAI_EMBEDDING_MODEL
                    )
                    batch_scores = [
                        np.dot(r.embedding, focus_keyword_embedding)
                        / (np.linalg.norm(r.embedding) * np.linalg.norm(focus_keyword_embedding))
                        for r in response.data
                    ]
                    similarity_scores.extend(batch_scores)
                except Exception as batch_error:
                    error_str = str(batch_error).lower()
                    if any(term in error_str for term in ["timeout", "rate limit", "quota", "capacity"]):
                        logger.warning(f"Retryable error in batch embedding: {error_str}")
                        raise Retry(defer=RETRY_DELAY * 2)
                    raise

            return KeywordEmbeddingResponse(similarity_scores=similarity_scores, error=None)
        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)

            # Check for various timeout and network related errors
            error_str = str(e).lower()
            if any(
                term in error_str
                for term in [
                    "rate",
                    "timeout",
                    "timed out",
                    "connection",
                    "network",
                    "server",
                    "unavailable",
                    "overloaded",
                    "busy",
                    "retry",
                    "limit",
                    "quota",
                    "capacity",
                ]
            ):
                logger.warning(f"Retryable error detected in embeddings: {error_str}")
                raise Retry(defer=RETRY_DELAY * 2)

            return KeywordEmbeddingResponse(similarity_scores=[], error=error_msg)


# Core extraction functions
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


# Storage and processing functions
async def store_keywords_in_database(
    keywords: list[str],
    document_id: int,
    snapshot_id: int | None,
    source: str,
    language: str,
) -> int:
    """Store keywords in the database with optimized transaction patterns.

    Args:
        keywords: List of keywords to store
        document_id: ID of the document
        snapshot_id: ID of the snapshot
        source: Source of the keywords (tracked_page or competitor)
        language: Language of the keywords

    Returns:
        int: Number of keywords processed
    """
    # Update snapshot metadata with extraction timestamp
    if snapshot_id is not None:
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Update snapshot metadata with extraction timestamp
                refreshed_snapshot: PageSnapshot | CompetitorSnapshot | None = None
                if source == "competitor":
                    refreshed_snapshot = await session.get(
                        CompetitorSnapshot, snapshot_id
                    )
                else:
                    refreshed_snapshot = await session.get(PageSnapshot, snapshot_id)

                if refreshed_snapshot:
                    refreshed_snapshot.page_metadata = {
                        **(refreshed_snapshot.page_metadata or {}),
                        "keyword_extraction_timestamp": datetime.now(UTC).isoformat(),
                    }

    # Use batch insert for better performance
    try:
        # Get snapshot for competitor keyword associations separately if needed
        snapshot: CompetitorSnapshot | None = None
        if source == "competitor" and snapshot_id is not None:
            async with get_db_session() as snapshot_session:
                snapshot = await snapshot_session.get(CompetitorSnapshot, snapshot_id)

        # Use a fresh session specifically for batch insertion
        async with get_db_session() as keyword_session:
            try:
                # Use the batch insert function for better performance
                keyword_ids = await batch_insert_keywords(
                    db=keyword_session,
                    keywords=keywords,
                    document_id=document_id,
                    language=language,
                    source=source,
                    ai_suggested=False,
                )

                # If this is a competitor snapshot, create the competitor-keyword associations
                if source == "competitor" and snapshot and keyword_ids:
                    # Create competitor snapshot keyword associations in bulk
                    now = datetime.now(UTC)
                    competitor_keyword_values = [
                        {
                            "competitor_snapshot_id": snapshot.id,
                            "keyword_id": keyword_id,
                            "created_at": now,
                            "updated_at": now,
                            "coverage_score": 0.0,
                            "is_deleted": False,
                        }
                        for keyword_id in keyword_ids
                    ]

                    if competitor_keyword_values:
                        # Use our new bulk insert utility for better conflict handling
                        await bulk_insert_with_conflict_handling(
                            session=keyword_session,
                            table=cast(Table, CompetitorSnapshotKeyword.__table__),
                            values=competitor_keyword_values,
                            unique_constraint="uq_competitor_snapshot_keyword",
                        )

                logger.info(f"Successfully inserted {len(keyword_ids)} keywords from {source} snapshot {snapshot_id}")
                return len(keyword_ids)

            except Exception as e:
                logger.error(f"Error in batch keyword insertion: {str(e)}")
                # Fall back to individual insertion
                logger.info("Falling back to individual keyword insertion")

                # Process each keyword individually
                processed_keywords = 0
                for keyword_text in keywords:
                    try:
                        # Create or find keyword
                        stmt_k_id = (
                            pg_insert(Keyword)
                            .values(
                                keyword_text=keyword_text,
                                language=language,
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False,
                            )
                            .on_conflict_do_nothing(
                                constraint="uq_keyword_text_language"
                            )
                            .returning(Keyword.id)
                        )
                        result_k_id = await keyword_session.execute(stmt_k_id)
                        keyword_id = result_k_id.scalar_one_or_none()
                        volume: int | None = None
                        kd: int | None = None
                        intent: str | None = None

                        # If keyword already exists, get its ID
                        if keyword_id is None:
                            stmt_k_vals = select(
                                Keyword.id, Keyword.volume, Keyword.kd, Keyword.intent
                            ).where(
                                Keyword.keyword_text == keyword_text,
                                Keyword.language == language,
                            )
                            result_k_vals = await keyword_session.execute(stmt_k_vals)
                            if (keyword_vals := result_k_vals.first()) is not None:
                                keyword_id, volume, kd, intent = keyword_vals

                        # Create brief-keyword association
                        if keyword_id:
                            # Create brief-keyword link
                            stmt_bk = (
                                pg_insert(BriefKeyword)
                                .values(
                                    document_id=document_id,
                                    keyword_id=keyword_id,
                                    volume=volume,
                                    kd=kd,
                                    intent=intent,
                                    source=source,
                                    is_primary=False,
                                    suggested=False,
                                    ai_suggested=False,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC),
                                    is_deleted=False,
                                )
                                .on_conflict_do_nothing(constraint="uq_brief_keyword")
                            )
                            await keyword_session.execute(stmt_bk)

                            # Create competitor association if needed
                            if source == "competitor" and snapshot:
                                stmt_csk = (
                                    pg_insert(CompetitorSnapshotKeyword)
                                    .values(
                                        competitor_snapshot_id=snapshot.id,
                                        keyword_id=keyword_id,
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC),
                                        coverage_score=0.0,
                                        is_deleted=False,
                                    )
                                    .on_conflict_do_nothing(
                                        constraint="uq_competitor_snapshot_keyword"
                                    )
                                )
                                await keyword_session.execute(stmt_csk)

                            processed_keywords += 1
                    except Exception as keyword_error:
                        logger.error(f"Error processing keyword '{keyword_text}': {str(keyword_error)}")
                        # Continue to next keyword

                # Commit all changes
                await keyword_session.commit()
                logger.info(f"Processed {processed_keywords} keywords individually")
                return processed_keywords

    except Exception as e:
        logger.error(f"Error in keyword storage: {str(e)}")
        raise

    # Fallback return value
    return 0


# Graph-compatible workflow functions
@observe(name="process_keyword_extraction_for_graph", as_type="span")
async def process_keyword_extraction_for_graph(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process keyword extraction for any document type using graph-based approach with progress tracking.

    This is the main entry point for the graph-based orchestrator. Works with Brief, KeywordAnalysis,
    and CompetitorAnalysis documents.

    Args:
        redis: Redis client
        document_id: ID of the document (Brief, KeywordAnalysis, or CompetitorAnalysis)
        force: If True, will force reprocessing of all steps even if data already exists

    Returns:
        dict[str, Any]: Results of the keyword extraction process
    """
    # Generic wrapper - determine document type and route accordingly
    from src.app.core.worker.tasks.document_tasks_generic import get_document_context
    from src.app.models.enums import DocumentType

    try:
        doc_context = await get_document_context(document_id)
        doc_type = doc_context["document_type"]
        logger.info(f"Processing keyword extraction for {doc_type.value} document {document_id}")
    except Exception as e:
        logger.error(f"Failed to get document context for {document_id}: {e}")
        raise ValueError(f"Document {document_id} not found or invalid")

    if doc_type == DocumentType.BRIEF or doc_type == DocumentType.KEYWORD_ANALYSIS:
        # For Brief documents, use the original implementation
        return await process_keyword_extraction_for_graph_brief(redis, document_id, force)

    elif doc_type == DocumentType.KEYWORD_ANALYSIS:
        # For KeywordAnalysis documents, use simplified implementation
        from src.app.core.worker.tasks.document_tasks_generic import build_task_key
        from src.app.core.worker.tasks.keyword_extraction import (
            _process_keyword_analysis_extraction,
        )

        task_key = build_task_key(doc_type, document_id, "keyword_extraction")
        return await _process_keyword_analysis_extraction(redis, document_id, force, task_key, doc_context)

    elif doc_type == DocumentType.COMPETITOR_ANALYSIS:
        # For CompetitorAnalysis documents, skip processing as per code review comment
        logger.info(f"Skipping keyword extraction for CompetitorAnalysis {document_id} - not applicable")
        return {"status": "skipped", "reason": "Keyword extraction not applicable for competitor analysis"}

    else:
        raise ValueError(f"Unsupported document type: {doc_type}")


@observe(
    name="process_keyword_extraction_for_graph_brief",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def process_keyword_extraction_for_graph_brief(redis: ArqRedis, document_id: int, force: bool = False) -> dict[str, Any]:
    """Process keyword extraction for a brief using graph-based approach with progress tracking.

    This contains the original Brief-specific implementation.

    Args:
        redis: Redis client
        document_id: ID of the document (Brief)
        force: If True, will force reprocessing of all steps even if data already exists

    Returns:
        dict[str, Any]: Results of the keyword extraction process
    """
    logger.info(f"Processing keyword extraction for document {document_id} with force={force}")

    # Initialize task status tracking
    task_key = f"task:document_{document_id}:keyword_extraction"

    # Initialize task status using utility function from utils.py
    await update_task_status(
        redis=redis, task_key=task_key, status="running", progress=0, task_name="keyword_extraction"
    )

    try:
        # Step 1: Get the document info first
        document = None
        focus_keyword = None

        # First transaction: Fetch document and check for primary keyword
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Get document data
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")
                if not document.focus_keyword:
                    raise ValueError(
                        f"No focus keyword found for document {document_id}"
                    )
                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document {document_id} does not support language requirement"
                    )

                # Check for primary keyword
                stmt_bk = select(BriefKeyword).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.is_primary.is_(True)
                )
                result_bk = await session.execute(stmt_bk)
                focus_keyword = result_bk.scalar_one_or_none()

        # Update progress to 10%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=10, task_name="keyword_extraction"
        )

        # Second transaction: Handle focus keyword if needed
        if not focus_keyword and document:
            logger.info("Focus keyword not added to the keyword tables, adding")

            # Create db_keyword in a separate transaction
            db_keyword_id = None
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt = (
                        pg_insert(Keyword)
                        .values(
                            keyword_text=document.focus_keyword.lower(),
                            language=document.language.value.lower(),
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False,
                        )
                        .on_conflict_do_update(
                            constraint="uq_keyword_text_language",
                            set_={
                                "updated_at": datetime.now(UTC),
                                "is_deleted": False,
                            },
                        )
                        .returning(Keyword.id)
                    )
                    db_keyword_id = (await session.execute(stmt)).scalar_one_or_none()
                    await session.commit()

            # Create brief-keyword association in a separate transaction
            if db_keyword_id:
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Create brief keyword association
                        focus_keyword = BriefKeyword(
                            document_id=document_id,
                            keyword_id=db_keyword_id,
                            is_primary=True,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False,
                        )
                        session.add(focus_keyword)
                        # Let context manager handle commit/rollback

        # Update progress to 20%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=20, task_name="keyword_extraction"
        )

        # Extra Step: Add previously manual added keywords for this focus keyword
        if focus_keyword and document:
            await add_manual_keywords_for_focus_keyword(
                document_id=document_id, focus_keyword_text=document.focus_keyword
            )

        # Step 2: Get tracked pages and competitors efficiently
        # Using optimized utility function from worker.utils
        tracked_pages = await get_tracked_pages(document_id)

        # Get competitors with optimized transaction
        competitors: Sequence[CompetitorPage] = []
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                stmt_cp = select(CompetitorPage).join(BriefCompetitor).where(BriefCompetitor.document_id == document_id)
                result_cp = await session.execute(stmt_cp)
                competitors = result_cp.scalars().all()

        logger.info(
            f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages for keyword extraction"
        )

        # Update progress to 30%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=30, task_name="keyword_extraction"
        )

        # Step 3: Extract keywords from tracked pages
        tracked_page_jobs: list[Job | dict[str, str]] = []
        if tracked_pages:
            # Simpler implementation since we typically have just 1 tracked page
            for tracked_page in tracked_pages:
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Get latest snapshot
                        result = await session.execute(
                            select(PageSnapshot)
                            .where(PageSnapshot.tracked_page_id == tracked_page.id)
                            .order_by(PageSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot = result.scalar_one_or_none()

                        if snapshot:
                            # Generate deterministic job ID
                            job_id = get_deterministic_job_id(
                                "extract_keywords_from_snapshot_", snapshot.id, f"document_{document_id}"
                            )

                            # Check if job is already running
                            job_status = await get_job_status_safely(job_id, redis)
                            if job_status in ["queued", "in_progress"]:
                                logger.info(
                                    f"Job already queued for tracked page {tracked_page.id} with status: {job_status}"
                                )
                                tracked_page_jobs.append({"job_id": job_id, "status": job_status})
                                continue

                            # Enqueue job
                            job = await redis.enqueue_job(
                                "extract_keywords_from_snapshot",
                                snapshot.id,
                                document_id,
                                source="tracked_page",
                                force=force,
                                _queue_name=queue_name,
                                _job_id=job_id,
                            )

                            if job:
                                logger.info(f"Successfully queued extraction job for tracked page {tracked_page.id}")
                                tracked_page_jobs.append(job)
                            else:
                                logger.info(f"Job already queued for tracked page {tracked_page.id}")
                                tracked_page_jobs.append({"job_id": job_id, "status": "unknown"})
                        else:
                            logger.warning(f"No snapshot found for tracked page {tracked_page.id}")

        # Step 4: Extract keywords from competitors using batch_process_with_semaphore
        competitor_jobs = []
        if competitors:

            async def process_competitor(competitor: CompetitorPage) -> Job | dict[str, str] | None:
                # Skip blacklisted domains
                if any(domain_name in competitor.url for domain_name in settings.DOMAIN_BLACKLIST):
                    logger.info(f"Competitor page {competitor.url} is blacklisted, skipping")
                    return None

                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        # Get latest snapshot
                        result = await session.execute(
                            select(CompetitorSnapshot)
                            .where(CompetitorSnapshot.competitor_page_id == competitor.id)
                            .order_by(CompetitorSnapshot.scraped_at.desc())
                            .limit(1)
                        )
                        snapshot = result.scalar_one_or_none()

                        if snapshot:
                            # Generate deterministic job ID
                            job_id = get_deterministic_job_id(
                                "extract_keywords_from_snapshot_", snapshot.id, f"document_{document_id}"
                            )

                            # Check if job is already running
                            job_status = await get_job_status_safely(job_id, redis)
                            if job_status in ["queued", "in_progress"]:
                                logger.info(
                                    f"Job already queued for competitor {competitor.id} with status: {job_status}"
                                )
                                return {"job_id": job_id, "status": job_status}

                            # Enqueue job
                            job = await redis.enqueue_job(
                                "extract_keywords_from_snapshot",
                                snapshot.id,
                                document_id,
                                source="competitor",
                                force=force,
                                _queue_name=queue_name,
                                _job_id=job_id,
                            )

                            if job:
                                logger.info(f"Successfully queued extraction job for competitor {competitor.id}")
                                return job
                            else:
                                logger.info(f"Job already queued for competitor {competitor.id}")
                                return {"job_id": job_id, "status": "unknown"}
                        else:
                            logger.warning(f"No snapshot found for competitor {competitor.id}")
                            return None

            # Process competitors with concurrency control
            competitor_results = await batch_process_with_semaphore(
                competitors,
                process_competitor,
                batch_size=5,  # Process all competitors in one batch since we have max 5
                max_concurrency=5,  # Allow all to run concurrently
            )

            competitor_jobs = [job for job in competitor_results if job is not None]

        # Step 4.5: Extract keywords from Snippets
        snippet_job_id = get_deterministic_job_id("extract_keywords_from_snippets", document_id)
        job_status = await get_job_status_safely(snippet_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Snippet keywords job already running with status: {job_status}")
            snippet_job = {"job_id": snippet_job_id, "status": job_status}
        else:
            snippet_job = await redis.enqueue_job(
                "extract_keywords_from_snippets", document_id, force=force, _queue_name=queue_name, _job_id=snippet_job_id
            )
            logger.info("Queued job for extracting keywords from snippets")

        # Step 5: Queue SEMrush related keywords
        semrush_job_id = get_deterministic_job_id("related_keywords_semrush", document_id)
        job_status = await get_job_status_safely(semrush_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"SEMrush related keywords job already running with status: {job_status}")
            semrush_job = {"job_id": semrush_job_id, "status": job_status}
        else:
            semrush_job = await redis.enqueue_job(
                "get_related_keywords_semrush", document_id, force=force, _queue_name=queue_name, _job_id=semrush_job_id
            )
            logger.info("Queued job for getting related keywords from SEMrush")

        # Combine all jobs
        all_jobs = tracked_page_jobs + competitor_jobs
        if snippet_job:
            all_jobs.append(snippet_job)
        if semrush_job:
            all_jobs.append(semrush_job)

        # Step 5.5: Get Google Ads keywords
        google_ads_job_id = get_deterministic_job_id("related_keywords_google_ads", document_id)
        job_status = await get_job_status_safely(google_ads_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Google Ads related keywords job already running with status: {job_status}")
            google_ads_job = {"job_id": google_ads_job_id, "status": job_status}
        else:
            google_ads_job = await redis.enqueue_job(
                "get_google_ads_keywords", document_id, force=force, _queue_name=queue_name, _job_id=google_ads_job_id
            )
            logger.info("Queued job for getting related keywords from Google Ads")
            if google_ads_job:
                all_jobs.append(google_ads_job)
            else:
                logger.warning("Failed to queue Google Ads related keywords job")

        # Step 5.6: Get Google Autocomplete Keywords
        google_autocomplete_job_id = get_deterministic_job_id("get_google_autocomplete_suggestions", document_id)
        job_status = await get_job_status_safely(google_autocomplete_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Google Autocomplete related keywords job already running with status: {job_status}")
            google_autocomplete_job = {"job_id": google_autocomplete_job_id, "status": job_status}
        else:
            google_autocomplete_job = await redis.enqueue_job(
                "get_google_autocomplete_suggestions",
                document_id,
                force=force,
                _queue_name=queue_name,
                _job_id=google_autocomplete_job_id,
            )
            logger.info("Queued job for getting related keywords from Google Autocomplete")
            if google_autocomplete_job:
                all_jobs.append(google_autocomplete_job)
            else:
                logger.warning("Failed to queue Google Autocomplete related keywords job")

        # Update progress to 50%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=50,
            task_name="keyword_extraction",
            metadata={"job_count": len(all_jobs)},
        )

        # Step 6: Wait for extraction jobs
        actual_jobs = [job for job in all_jobs if isinstance(job, Job)]

        if actual_jobs:
            try:
                # Use utility for batch job processing with proper timeouts
                batch_results = await get_batch_job_results(
                    jobs=actual_jobs,
                    batch_size=5,  # Process all jobs in one batch since we have few
                    timeout_per_batch=300,  # 5 minutes per batch
                    default_value={"status": "timeout", "message": "Job timed out"},
                )

                # Count completed jobs
                completed = sum(
                    1
                    for result in batch_results
                    if not isinstance(result, Exception)
                    and not (isinstance(result, dict) and result.get("status") == "timeout")
                )
                failed = len(batch_results) - completed

                if failed > 0:
                    logger.warning(f"Completed {completed} jobs with {failed} failures")
                else:
                    logger.info(f"Successfully completed all {completed} extraction jobs")

            except Exception as e:
                logger.error(f"Error waiting for extraction jobs: {str(e)}")
                # Continue despite errors

        # Update progress to 70%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=70, task_name="keyword_extraction"
        )

        # Step 7: Calculate competitor usage and gap
        gap_job_id = get_deterministic_job_id("gap_calculation", document_id)
        job_status = await get_job_status_safely(gap_job_id, redis)

        if job_status in ["queued", "in_progress"]:
            logger.info(f"Gap calculation job already running with status: {job_status}")
        else:
            gap_job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap", document_id, force=force, _queue_name=queue_name, _job_id=gap_job_id
            )

            if gap_job:
                try:
                    gap_result = await wait_for_job_with_timeout(
                        gap_job,
                        timeout=180,  # 3 minutes
                        default_value={"status": "timeout", "message": "Gap calculation timed out"},
                    )
                    logger.info("Competitor usage and gap calculation completed")
                except Exception as e:
                    logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")

        # Update progress to 80%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=80, task_name="keyword_extraction"
        )

        # 8: Get SEMrush data for keywords if needed
        should_get_semrush = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id, or_(Keyword.volume.isnot(None), Keyword.kd.isnot(None))
                        )
                    )
                    result_sc = await session.execute(stmt_sc)
                    semrush_count = result_sc.scalar_one()
                    should_get_semrush = semrush_count == 0

        if should_get_semrush:
            semrush_data_job_id = get_deterministic_job_id("get_keyword_data_from_semrush", document_id)
            job_status = await get_job_status_safely(semrush_data_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing SEMrush data job for document {document_id}")
                job = await redis.enqueue_job(
                    "get_keyword_data_from_semrush",
                    document_id,
                    force=force,
                    _queue_name=queue_name,
                    _job_id=semrush_data_job_id,
                )

                if job:
                    logger.info(f"Waiting for SEMrush data for document {document_id}")
                    try:
                        # Wait with increased timeout
                        result = await wait_for_job_with_timeout(
                            job,
                            timeout=600,  # 10 minutes - increased for reliability
                            default_value={"status": "timeout"},
                        )
                        if result and isinstance(result, dict) and result.get("status") == "success":
                            logger.info(f"SEMrush data successfully fetched for document {document_id}")
                        else:
                            logger.warning(f"SEMrush data task completed with result: {result}")
                    except Exception as e:
                        logger.error(f"Error waiting for SEMrush data job: {str(e)}")
                else:
                    logger.info(f"SEMrush data job already queued for document {document_id}")
            else:
                logger.info(f"SEMrush data job already running with status: {job_status}")
        else:
            logger.info(f"Skipping SEMrush data for document {document_id} (already exists)")

        # Step 9: Process final tasks in parallel
        final_tasks = []

        # 9.1: Calculate keyword embeddings if needed
        should_embed = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.cosine_similarity.isnot(None)
                    )
                    result_ec = await session.execute(stmt_ec)
                    embedded_count = result_ec.scalar_one()
                    should_embed = embedded_count == 0

        if should_embed:
            embeddings_job_id = get_deterministic_job_id("get_keyword_embeddings", document_id)
            job_status = await get_job_status_safely(embeddings_job_id, redis)

            if job_status not in ["queued", "in_progress"]:

                async def calculate_embeddings() -> Any:
                    job = await redis.enqueue_job(
                        "get_keyword_embeddings",
                        document_id,
                        force=force,
                        _queue_name=queue_name,
                        _job_id=embeddings_job_id,
                    )
                    if job:
                        return await wait_for_job_with_timeout(job, timeout=300, default_value={"status": "timeout"})
                    return {"status": "already_queued"}

                final_tasks.append(calculate_embeddings())

        # 9.2: get keyword intents if needed
        should_get_intents = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ic = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.intent.is_(None),
                    )
                    result_ic = await session.execute(stmt_ic)
                    intent_count = result_ic.scalar_one()
                    should_get_intents = intent_count > 0

        if should_get_intents:
            intents_job_id = get_deterministic_job_id("get_keyword_intents", document_id)
            job_status = await get_job_status_safely(intents_job_id, redis)

            if job_status not in ["queued", "in_progress"]:

                async def get_intents():
                    job = await redis.enqueue_job(
                        "get_keyword_intents",
                        document_id,
                        force=force,
                        _queue_name=queue_name,
                        _job_id=intents_job_id,
                    )
                    if job:
                        return await wait_for_job_with_timeout(job, timeout=300, default_value={"status": "timeout"})
                    return {"status": "already_queued"}

                final_tasks.append(get_intents())

        # Execute final tasks in parallel if any
        if final_tasks:
            final_results = await asyncio.gather(*final_tasks, return_exceptions=True)
            logger.info(f"Completed {len(final_tasks)} final tasks")

        # 8.1: Score keywords if needed
        should_score = True
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.score.isnot(None)
                    )
                    result_sc = await session.execute(stmt_sc)
                    scored_count = result_sc.scalar_one()
                    should_score = scored_count == 0

        if should_score:
            scoring_job_id = get_deterministic_job_id("score_keywords", document_id)
            job_status = await get_job_status_safely(scoring_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                job = await redis.enqueue_job(
                    "score_keywords", document_id, force=force, _queue_name=queue_name, _job_id=scoring_job_id
                )
                if job:
                    logger.info(f"Waiting for keyword scoring for document {document_id}")
                    try:
                        result = await wait_for_job_with_timeout(job, timeout=180, default_value={"status": "timeout"})
                        if result and isinstance(result, dict) and result.get("status") == "success":
                            logger.info(
                                f"Keyword scoring completed for document {document_id}"
                            )
                        else:
                            logger.warning(f"Keyword scoring task completed with result: {result}")
                    except Exception as e:
                        logger.error(f"Error waiting for keyword scoring job: {str(e)}")
                else:
                    logger.info(
                        f"Keyword scoring job already queued for document {document_id}"
                    )

            else:
                logger.info(f"Keyword scoring job already running with status: {job_status}")
        else:
            logger.info(
                f"Skipping keyword scoring for document {document_id} (already exists)"
            )

        # Update progress to 90%
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=90, task_name="keyword_extraction"
        )

        # Update brief metadata
        try:
            # Use update_brief_metadata utility from task_helpers
            await update_brief_metadata(
                document_id,
                {
                    "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                    "keyword_extraction_status": "completed",
                    "keyword_extraction_stats": {
                        "tracked_pages_processed": len(tracked_page_jobs),
                        "competitors_processed": len(competitor_jobs),
                        "total_jobs": len(all_jobs),
                    },
                    "keyword_embeddings_completed_at": datetime.now(UTC).isoformat(),
                    "semrush_data_completed_at": datetime.now(UTC).isoformat(),
                },
            )
        except Exception as e:
            logger.error(f"Error updating brief metadata: {str(e)}")

        # Update progress to 100%
        await update_task_status(
            redis=redis, task_key=task_key, status="completed", progress=100, task_name="keyword_extraction"
        )

        return {
            "status": "success",
            "keywords_processed": len(all_jobs),
            "tracked_pages_processed": len(tracked_page_jobs),
            "competitors_processed": len(competitor_jobs),
        }
    except Exception as e:
        error_msg = f"Error processing keyword extraction: {str(e)}"
        logger.error(error_msg)

        # Update status to error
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


# Main entry point used by legacy code
async def extract_keywords(ctx: Mapping[str, Any], document_id: int, force: bool = False, **kwargs: Any) -> dict[str, Any]:
    """Legacy entry point that now redirects to the graph-based implementation.

    This function has been replaced by process_keyword_extraction_for_graph and should not be
    used directly in new code. It's maintained for backward compatibility.

    Args:
        ctx: Worker context
        document_id: Document ID (formerly brief_id)
        force: If True, will force reprocessing of all steps even if data already exists
        **kwargs: Additional keyword arguments, including _ctx which may be passed by ARQ

    Returns:
        dict: Result of keyword extraction
    """
    logger.info(
        f"Legacy extract_keywords function called for document {document_id}, delegating to graph-based implementation with force={force}"
    )

    # Delegate to the graph-based implementation
    redis = ctx["redis"]
    return await process_keyword_extraction_for_graph(redis, document_id, force=force)


# Worker-compatible entry point for snapshot processing
@observe(
    name="extract_keywords_from_snapshot",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def extract_keywords_from_snapshot(
    ctx: dict[str, Any], snapshot_id: int, document_id: int, source: str = "tracked_page", force: bool = False
) -> str:
    """Extract keywords from a snapshot with optimized progress tracking.

    Args:
        ctx: Worker context
        snapshot_id: ID of the snapshot
        document_id: ID of the document (formerly brief_id)
        source: Source of the keywords ('tracked_page' or 'competitor')
        force: If True, will force reprocessing even if keywords already exist

    Returns:
        str: Result message
    """
    log = logger.bind(snapshot_id=snapshot_id, document_id=document_id, source=source)
    log.info("Starting keyword extraction")

    # Create Redis client and task key for status tracking
    redis = ctx.get("redis")
    task_key = f"task:snapshot_{snapshot_id}:keyword_extraction"

    # Process with proper progress tracking
    try:
        # Initialize task status if Redis is available
        if redis:
            # Check if task already completed
            is_valid = await is_valid_key_type(redis, task_key, "hash")
            if is_valid:
                task_data = await safe_hgetall(redis, task_key, {})
                if task_data.get("status") == "completed" and not force:
                    log.info(f"Task for snapshot {snapshot_id} already completed according to Redis")
                    return f"Task already completed for snapshot {snapshot_id}"
                elif task_data.get("status") == "running":
                    log.info(f"Task for snapshot {snapshot_id} already running according to Redis")

            # Initialize task status
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="keyword_extraction",
                metadata={"document_id": str(document_id), "source": source},
            )

        # Process the snapshot with optimized transaction patterns
        async with optimized_transaction_pattern() as session:
            # Get the snapshot and document data
            document = None
            snapshot: CompetitorSnapshot | PageSnapshot | None
            has_existing_keywords = False

            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get the snapshot based on source
                if source == "competitor":
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                    stmt_ch = select(CompetitorHeading).where(CompetitorHeading.competitor_snapshot_id == snapshot_id)
                    result_ch = await session.execute(stmt_ch)
                    headers_ch = result_ch.scalars().all()
                    content = "\n".join([header.text for header in headers_ch])
                    metadata = snapshot.page_metadata.get("metadata", {})
                    if metadata:
                        title = metadata.get("title") or metadata.get("ogTitle") or metadata.get("og:title")
                        description = (
                            metadata.get("description")
                            or metadata.get("ogDescription")
                            or metadata.get("og:description")
                        )
                        content = f"{title}\n{description}\n{content}"
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
                    stmt_sh = select(SnapshotHeading).where(SnapshotHeading.snapshot_id == snapshot_id)
                    result_sh = await session.execute(stmt_sh)
                    headers_sh = result_sh.scalars().all()
                    content = "Headers:\n" + "\n".join(
                        [header.text for header in headers_sh]
                    )
                    metadata = snapshot.page_metadata.get("metadata", {})
                    if metadata:
                        title = metadata.get("title") or metadata.get("ogTitle") or metadata.get("og:title")
                        description = (
                            metadata.get("description")
                            or metadata.get("ogDescription")
                            or metadata.get("og:description")
                        )
                        content = f"{title}\n{description}\n{content}"

                # Check if keywords have already been extracted
                if (
                    snapshot.page_metadata and snapshot.page_metadata.get("keyword_extraction_timestamp")
                ) and not force:
                    # Check for existing keyword associations
                    if source == "competitor":
                        stmt = (
                            select(CompetitorSnapshotKeyword)
                            .where(CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id)
                            .limit(1)
                        )
                    else:
                        stmt = (
                            select(BriefKeyword)
                            .where(BriefKeyword.document_id == document_id, BriefKeyword.source == source)
                            .limit(1)
                        )

                    result = await session.execute(stmt)
                    has_existing_keywords = result.scalar_one_or_none() is not None

                # Get the document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document with id {document_id} does not have language requirement"
                    )

            # Update progress
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=20, task_name="keyword_extraction"
                )

            # Early return if already processed and not forced
            if has_existing_keywords and not force:
                log.info(f"Keywords already extracted for snapshot {snapshot_id}")

                # Update Redis status to completed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result="Keywords already extracted",
                    )

                return f"Keywords already extracted for snapshot {snapshot_id}"

            # Check for content
            if not content:
                log.warning(f"No content found for snapshot {snapshot_id}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error="No content found",
                    )

                return "No content found"

            # Update progress
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=40, task_name="keyword_extraction"
                )

            # Step 2: Extract keywords outside of transaction
            # Extract keywords with AI
            try:
                keywords = await extract_keywords_from_content(
                    content=content,
                    focus_keyword=document.focus_keyword,
                    language=document.language.value,
                    worker_ctx=ctx,
                )

                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis, task_key=task_key, status="running", progress=70, task_name="keyword_extraction"
                    )

            except Exception as e:
                log.error(f"Error extracting keywords: {str(e)}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error=f"Error extracting keywords: {str(e)}",
                    )

                # Check if it's a retry exception
                if hasattr(e, "defer") or "Retry" in str(type(e)):
                    log.info(f"Retrying keyword extraction for snapshot {snapshot_id}")
                    raise

                return f"Error extracting keywords: {str(e)}"

            # Step 3: Store keywords in database
            try:
                processed_keywords = await store_keywords_in_database(
                    keywords=keywords,
                    document_id=document_id,
                    snapshot_id=snapshot_id,
                    source=source,
                    language=document.language.value.lower(),
                )

                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result=f"Successfully extracted {processed_keywords} keywords",
                    )

                return f"Successfully extracted {processed_keywords} keywords from {source} snapshot {snapshot_id}"

            except Exception as e:
                log.error(f"Error storing keywords: {str(e)}")

                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error=f"Error storing keywords: {str(e)}",
                    )

                return f"Error storing keywords: {str(e)}"

    except Retry:
        # This is a special case for retryable errors - pass through to let ARQ handle it
        log.warning(f"Retryable error for snapshot {snapshot_id}")

        # Update Redis status if available
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="retry", progress=30, error="Rate limit or timeout, retrying"
            )

        raise  # Re-raise Retry exception to let ARQ handle it properly

    except Exception as e:
        log.error(f"Unexpected error in keyword extraction: {str(e)}")

        # Update Redis status if available
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=str(e))

        # Wrap in more informative exception
        raise Exception(f"Failed to extract keywords: {str(e)}")


@observe(
    name="extract_keywords_from_snippets",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def extract_keywords_from_snippets(
    ctx: MutableMapping[str, Any], document_id: int, force: bool = False
) -> dict[str, Any]:
    """Extract keywords from SERP snippets with optimized progress tracking.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will force reprocessing even if keywords already exist

    Returns:
        str: Result message
    """
    logger.info(
        f"Extracting keywords from SERP snippets for document {document_id}, force={force}"
    )
    redis = ctx.get("redis")
    task_key = f"task:keyword_extraction_snippets_{document_id}"
    try:
        async with optimized_transaction_pattern() as session:
            document = None
            has_extracted_keywords = False

            # Step 1: Query data with a short transaction
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document with id {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document with id {document_id} does not support language requirement"
                    )

                stmt_bk = select(
                    exists().where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.source == "snippets",
                        BriefKeyword.is_deleted.is_(False),
                    )
                )

                has_extracted_keywords = bool(await session.scalar(stmt_bk))

                stmt_se = (
                    select(SerpEntry.snippet, SerpEntry.title)
                    .join(SerpQuery)
                    .where(SerpQuery.document_id == document_id)
                )
                result_se = await session.execute(stmt_se)
                snippets = result_se.all()
                content = "\n".join("\n".join(part for part in snippet if part is not None) for snippet in snippets)

            # Extract keywords from the brief keywords
            if has_extracted_keywords and not force:
                logger.info(
                    f"Keywords already extracted from SERP snippets for document {document_id}, skipping"
                )
                return {"status": "skipped", "message": "snippet keywords already exist"}

            if not content:
                logger.warning(f"No snippet content found for document {document_id}")
                return {"status": "skipped", "message": "no snippet content found"}

            logger.info(
                f"Extracting keywords from SERP snippets for document {document_id}"
            )

            try:
                keywords = await extract_keywords_from_content(
                    content=content,
                    focus_keyword=document.focus_keyword,
                    language=document.language.value,
                    worker_ctx=ctx,
                )

                # Update progress
                logger.info(
                    f"Extracted {len(keywords)} keywords from SERP snippets for document {document_id}"
                )

            except Exception as e:
                # Check if it's a retry exception
                logger.error(f"Error extracting keywords: {str(e)}")
                if hasattr(e, "defer") or "Retry" in str(type(e)):
                    logger.info(
                        f"Retrying snippet keyword extraction for document {document_id}"
                    )
                    raise
                error_msg = f"Error extracting keywords from SERP snippets {e.__traceback__}: {str(e)}"
                return {"status": "error", "message": error_msg}

            # Step 3: Store keywords in database
            try:
                keywords_ids = await batch_insert_keywords(
                    db=session,
                    keywords=keywords,
                    document_id=document_id,
                    source="snippets",
                    language=document.language.value.lower(),
                )

                return {
                    "status": "success",
                    "message": f"Successfully extracted {len(keywords_ids)} keywords from SERP snippets for document {document_id}",
                }

            except Exception as e:
                logger.error(f"Error storing keywords: {str(e)}")
                return {"status": "error", "message": f"Error storing keywords: {str(e)}"}

    except Retry:
        # This is a special case for retryable errors - pass through to let ARQ handle it
        logger.warning(f"Retryable error for document {document_id}")

        raise  # Re-raise Retry exception to let ARQ handle it properly

    except Exception as e:
        logger.error(f"Unexpected error in keyword extraction: {str(e)}")
        raise Exception(f"Failed to extract keywords, line {e.__traceback__}: {str(e)}")


async def calculate_competitor_usage_and_gap(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
) -> str:
    """Calculate keyword usage across competitors and identify content gaps.

    This function analyzes how keywords are used across competitors and identifies
    gaps where competitors are using keywords that the tracked page is not.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will force recalculation even if data already exists

    Returns:
        str: Result message
    """
    logger.info(
        f"Calculating competitor usage and gap for document {document_id}, force={force}"
    )

    try:
        # Skip if gap already calculated and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    # Check if data already exists
                    stmt_gc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.competitor_usage.isnot(None),
                    )
                    result_gc = await session.execute(stmt_gc)
                    gap_count = result_gc.scalar_one()

                    if gap_count > 0:
                        logger.info(
                            f"Competitor gap already calculated for brief {document_id}, skipping (use force=True to override)"
                        )
                        return "✅ Competitor usage and gap already calculated"

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            keywords = None
            competitors = None
            tracked_snapshot = None

            async with session.begin():
                # Get keywords
                stmt_bk = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id)
                )
                result_bk = await session.execute(stmt_bk)
                keywords = result_bk.all()

                # Get competitor IDs
                stmt_cp = (
                    select(CompetitorPage.id)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.document_id == document_id)
                )
                result_cp = await session.execute(stmt_cp)
                competitor_ids = result_cp.scalars().all()

                # Get competitor snapshots
                stmt_cs = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                    .distinct(CompetitorSnapshot.competitor_page_id)
                    .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
                result_cs = await session.execute(stmt_cs)
                competitors = result_cs.scalars().all()

                # Get tracked page snapshot - FIXED: Get only the most recent snapshot
                stmt_ps = (
                    select(PageSnapshot)
                    .join(TrackedPage, PageSnapshot.tracked_page_id == TrackedPage.id)
                    .where(TrackedPage.document_id == document_id)
                    .order_by(PageSnapshot.scraped_at.desc())
                    .limit(1)
                )
                result_ps = await session.execute(stmt_ps)
                tracked_snapshot = result_ps.scalar_one_or_none()
                # Commit happens here, releasing locks

            # Step 2: Validate data outside of transaction
            if not keywords:
                logger.info(f"No keywords found for document {document_id}")
                raise ValueError(f"No keywords found for document {document_id}")

            if not competitors:
                logger.info(f"No competitors found for document {document_id}")
                raise ValueError(f"No competitors found for document {document_id}")

            if not tracked_snapshot:
                logger.info(
                    f"No tracked page snapshot found for document {document_id}"
                )
                # TODO: Handle the cases where this might be necessary(Brief generation)
                # raise ValueError(
                #     f"No tracked page snapshot found for document {document_id}"
                # )

            # Step 3: Process data without holding locks
            # Pre-compile regex patterns for better performance
            regex_patterns = {
                keyword_text: re.compile(rf"\b{re.escape(keyword_text)}\b", re.IGNORECASE)
                for _, keyword_text in keywords
            }

            # Initialize progress tracking
            total_keywords = len(keywords)
            processed_keywords = 0

            # Prepare the updates for bulk processing
            updates = []
            batch_size = 50  # Process in batches of 50

            # Process keywords in batches
            for i in range(0, len(keywords), batch_size):
                batch = keywords[i : i + batch_size]
                batch_updates = []

                for brief_keyword, keyword_text in batch:
                    try:
                        # Count occurrences in competitor content using pre-compiled pattern
                        pattern = regex_patterns[keyword_text]
                        values = []
                        for competitor in competitors:
                            count = (
                                len(pattern.findall(competitor.markdown_content)) if competitor.markdown_content else 0
                            )
                            values.append(count)

                        # Count occurrences in tracked page content
                        domestic_count = (
                            len(pattern.findall(tracked_snapshot.markdown_content))
                            if tracked_snapshot and tracked_snapshot.markdown_content
                            else 0
                        )

                        # Add to batch updates
                        batch_updates.append(
                            {
                                "brief_keyword_id": brief_keyword.id,
                                "competitor_usage": {"competitor_usage": values, "domestic_usage": domestic_count},
                            }
                        )

                        processed_keywords += 1
                        if processed_keywords % 10 == 0:  # Log progress every 10 keywords
                            logger.info(f"Processed {processed_keywords}/{total_keywords} keywords")

                    except Exception as e:
                        logger.error(f"Error processing keyword {keyword_text}: {str(e)}")
                        # Continue with next keyword instead of failing entire batch
                        continue

                # Step 4: Apply batch updates with a new transaction
                try:
                    async with session.begin():
                        for update in batch_updates:
                            brief_keyword = await session.get(BriefKeyword, update["brief_keyword_id"])
                            if brief_keyword:
                                brief_keyword.competitor_usage = update["competitor_usage"]
                    updates.extend(batch_updates)
                except SQLAlchemyError as e:
                    logger.error(f"Database error processing batch: {str(e)}")
                    # Retry logic for database errors
                    retry_count = 0
                    max_retries = 3
                    while retry_count < max_retries:
                        try:
                            await asyncio.sleep(1 * (retry_count + 1))  # Exponential backoff
                            async with session.begin():
                                for update in batch_updates:
                                    brief_keyword = await session.get(BriefKeyword, update["brief_keyword_id"])
                                    if brief_keyword:
                                        brief_keyword.competitor_usage = update["competitor_usage"]
                            updates.extend(batch_updates)
                            break
                        except SQLAlchemyError as retry_e:
                            retry_count += 1
                            if retry_count == max_retries:
                                logger.error(f"Failed to process batch after {max_retries} retries: {str(retry_e)}")
                                # Continue with next batch instead of failing entire process
                                break
                            logger.warning(f"Retry {retry_count} for batch processing: {str(retry_e)}")

            # Step 5: Update brief metadata with completion status
            try:
                async with session.begin():
                    document = await session.get(Document, document_id)
                    if document and isinstance(document, HasAnalysisMetadata):
                        document.analysis_metadata = {
                            **(document.analysis_metadata or {}),
                            "competitor_usage_completed_at": datetime.now(
                                UTC
                            ).isoformat(),
                            "competitor_usage_status": "completed",
                            "competitor_usage_stats": {
                                "total_keywords": total_keywords,
                                "processed_keywords": processed_keywords,
                                "successful_updates": len(updates),
                            },
                        }
            except SQLAlchemyError as e:
                logger.error(f"Error updating brief metadata: {str(e)}")
                # Don't raise here as the main task was completed

            logger.info(
                f"Completed processing {processed_keywords}/{total_keywords} keywords with {len(updates)} successful updates"
            )
            return "✅ Successfully calculated competitor usage and gap"

    except Exception as e:
        logger.exception(
            f"Error calculating competitor usage and gap for document {document_id}: {e}"
        )
        # Determine if we should retry based on the error type
        if isinstance(e, (SQLAlchemyError, ConnectionError)) or "deadlock" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        raise


def calculate_rankability(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """Rankability =

    100 * (   w_sim   * sim_norm +   w_intent* intent_norm +   w_kd    * kd_norm +   w_gap   * gap_norm ) / (w_sim +
    w_intent + w_kd + w_gap)
    """
    if row["kd"] is None or row["kd"] == 0:
        row["kd"] = 50.0  # Default KD if missing
    if any(metric is None for metric in row.values()):
        return None
    rankability_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
        "gap": weights["gap_w"] * (row["gap"] / 100),
        "kd": weights["kd_w"] * (1 - (row["kd"] / 100)),  # Inverted KD
    }
    divider = (
        weights["intent_w"]
        + weights["similarity_w"]
        + weights["kd_w"]
        + weights["gap_w"]
    )
    if divider <= 0.01:
        return None
    rankability_score = 100 * sum(rankability_contribs.values()) / divider
    return rankability_score


def calculate_opportunity(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """Opportunity =

    100 * (   w_sv    * sv_norm +   w_sim   * sim_norm +   w_intent* intent_norm +   w_gap   * gap_norm ) / (w_sv +
    w_sim + w_intent + w_gap)
    """
    # Allow sv_norm to be None, but no other metric
    if any(value is None for key, value in row.items() if key != "sv_norm"):
        return None

    opportunity_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
        "gap": weights["gap_w"] * (row["gap"] / 100),
    }

    divider = weights["intent_w"] + weights["similarity_w"] + weights["gap_w"]

    sv_norm = row.get("sv_norm")
    if sv_norm is not None:
        opportunity_contribs["sv"] = weights["sv_w"] * sv_norm
        divider += weights["sv_w"]

    if divider <= 0.01:
        return 0.0
    opportunity_score = 100 * sum(opportunity_contribs.values()) / divider
    return opportunity_score


def calculate_strategic_fit(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """StrategicFit =

    100 * (   w_sim   * sim_norm +   w_intent* intent_norm ) / (w_sim + w_intent)
    """
    if any(metric is None for metric in row.values()):
        return None
    strategic_fit_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
    }
    divider = weights["intent_w"] + weights["similarity_w"]
    if divider <= 0.01:
        return None
    strategic_fit_score = 100 * sum(strategic_fit_contribs.values()) / divider
    return strategic_fit_score


def normalize_weights(
    weights: Sequence[float], dims: int = 5
) -> list[float]:
    # dims: intent, sv, gap, similarity, kd
    if len(weights) != dims:
        raise ValueError(f"Expected {dims} weights, got {len(weights)}")

    cleaned = [max(0.0, float(w)) for w in weights]
    s = sum(cleaned)
    if s <= 0:
        # fallback: equal weights if user sends all zeros
        return [1.0 / dims] * dims
    return [w / s for w in cleaned]


def _as_set(x: Any) -> set[str]:
    if x is None:
        return set()
    if isinstance(x, str):
        return {str(v) for v in x}
    if isinstance(x, (list, tuple, set)):
        return {str(v) for v in x if v is not None}
    return {str(x)}


def intent_match(primary_intent: str | None, keyword_intent: str | None) -> float:
    p = _as_set(primary_intent)
    k = _as_set(keyword_intent)
    return 1.0 if (p and k and (p & k)) else 0.0


def volume_norm(volume: int | None) -> float | None:
    if volume is None:
        return None
    # your current /6 normalization can exceed 1 if volume is huge; clamp
    v: float = np.log10(volume + 1) / 6.0
    return max(0.0, min(1.0, v))


def difficulty_norm(kd: float | None) -> float | None:
    if kd is None:
        return 0.5
    if kd == 0:
        return 0.5
    v = 1.0 - (kd / 100.0)
    return max(0.0, min(1.0, v))


def gap_flag(competitor_usage: dict | None) -> float:
    if not competitor_usage or not isinstance(competitor_usage, dict):
        return 0.0
    comp_usage = competitor_usage.get("competitor_usage", [])
    dom_usage = competitor_usage.get("domestic_usage", 0)
    return 1.0 if (comp_usage and any(comp_usage) and dom_usage == 0) else 0.0

@dataclass(frozen=True)
class KeywordScoringRow:
    brief_keyword_id: int
    keyword_id: int
    intent: Any
    volume: int | None
    competitor_usage: dict | None
    cosine_similarity: float | None
    kd: float | None  # 0..100 expected


@dataclass(frozen=True)
class KeywordScoringResult:
    brief_keyword_id: int
    score: float
    rankability_score: float | None
    opportunity_score: float | None
    strategic_fit_score: float | None
    # optionally include feature breakdown for UI/debug:
    intent_score: float
    volume_score: float | None
    gap_score: float
    similarity_score: float
    difficulty_score: float | None

def compute_scores(
    rows: Iterable[KeywordScoringRow],
    primary_intent: str | None,
    weights_raw: Sequence[float],
) -> list[KeywordScoringResult]:
    weights = normalize_weights(weights_raw)

    weights_dict = {
        "intent_w": weights[0],
        "sv_w": weights[1],
        "gap_w": weights[2],
        "similarity_w": weights[3],
        "kd_w": weights[4],
    }

    out: list[KeywordScoringResult] = []

    for r in rows:
        i = intent_match(primary_intent, r.intent)
        sv = volume_norm(r.volume)
        g = gap_flag(r.competitor_usage)
        sim = float(r.cosine_similarity or 0.0)
        kd_norm = difficulty_norm(r.kd)

        raw_features: list[float | None] = [i, sv, g, sim, kd_norm]

        effective_features: list[float] = []
        effective_weights: list[float] = []
        for f, w in zip(raw_features, weights):
            if f is None or w == 0:
                continue
            effective_features.append(float(f))
            effective_weights.append(float(w))

        if effective_weights:
            wsum = sum(effective_weights)
            nw = [w / wsum for w in effective_weights]
            score = sum(f * w for f, w in zip(effective_features, nw))
        else:
            score = 0.0

        # keep your derived scores consistent
        rankability_score = calculate_rankability(
            {"intent": i * 100, "similarity": sim * 100, "gap": g * 100, "kd": r.kd},
            weights_dict,
        )
        opportunity_score = calculate_opportunity(
            {"intent": i * 100, "similarity": sim * 100, "sv_norm": sv, "gap": g * 100},
            weights_dict,
        )
        strategic_fit_score = calculate_strategic_fit(
            {"intent": i * 100, "similarity": sim * 100},
            weights_dict,
        )

        out.append(
            KeywordScoringResult(
                brief_keyword_id=r.brief_keyword_id,
                score=score,
                rankability_score=rankability_score,
                opportunity_score=opportunity_score,
                strategic_fit_score=strategic_fit_score,
                intent_score=i,
                volume_score=sv,
                gap_score=g,
                similarity_score=sim,
                difficulty_score=kd_norm,
            )
        )

    return out


async def score_keywords(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    suggestion_count: int = 50,
) -> dict[str, Any]:
    """Score keywords based on various factors including intent, volume, and gap analysis.

    This function assigns a score to each keyword based on:
    1. Intent match with the primary keyword
    2. Search volume (from SEMrush data)
    3. Content gap (keyword is used by competitors but not in our content)
    4. Cosine similarity to the focus keyword

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate scores even if they already exist

    Returns:
        dict[str, Any]: Result with status and statistics
    """
    logger.info(f"Scoring keywords for document {document_id}, force={force}")

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    assert isinstance(redis, ArqRedis), "Redis client is not available in context"
    task_key = f"task:document_{document_id}:keyword_scoring"

    # Initialize task status
    if redis:
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=0, task_name="keyword_scoring"
        )

    try:
        async with optimized_transaction_pattern() as session:
            # Skip if scoring already done and not forced
            if not force:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.score.isnot(None)
                    )
                    result_sc = await session.execute(stmt_sc)
                    scored_count = result_sc.scalar_one()

                    if scored_count > 0:
                        msg = f"Keywords already scored for document {document_id}, skipping (use force=True to override)"
                        logger.info(msg)

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="keyword_scoring",
                                result="Keywords already scored",
                            )

                        return {"status": "skipped", "message": msg}

            # Get primary keyword intent and all keywords
            document = None
            primary_intent = None
            keywords = []

            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasAnalysisMetadata):
                    raise ValueError(
                        f"Document {document_id} is missing analysis metadata"
                    )

                # Get primary keyword intent
                stmt_bk = select(BriefKeyword).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.is_primary.is_(True)
                )
                result_bk = await session.execute(stmt_bk)
                primary_keyword = result_bk.scalar_one_or_none()

                if primary_keyword:
                    primary_intent = primary_keyword.intent
                else:
                    logger.warning(
                        f"No primary keyword found for document {document_id}"
                    )

                # Get all keywords with a join to get the text for logging
                stmt_bkt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id)
                )

                result_bkt = await session.execute(stmt_bkt)
                keywords_with_text = result_bkt.all()

                if not keywords_with_text:
                    msg = f"No keywords found for brief {document_id}"
                    logger.error(msg)

                    if redis:
                        await update_task_status(redis=redis, task_key=task_key, status="failed", error=msg)

                    return {"status": "error", "message": msg}

                keywords = [kw for kw, _ in keywords_with_text]
                keyword_texts = {kw.keyword_id: text for kw, text in keywords_with_text}

            # Update progress to 25%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=25,
                    task_name="keyword_scoring",
                    metadata={"keyword_count": len(keywords)},
                )

            # Step 2: Process keywords outside of transaction
            weights = document.analysis_metadata.get(
                "keyword_scoring_weights", settings.KEYWORD_SCORING_WEIGHTS
            )
            # keep your existing normalization to avoid behaviour changes
            weights = [
                w / sum(weights) for w in weights
            ]  # normalize weights just in case
            logger.info(f"Using scoring weights: {weights}")

            # quick index for debug logging later
            keyword_by_id = {kw.id: kw for kw in keywords}

            rows: list[KeywordScoringRow] = []
            for kw in keywords:
                rows.append(
                    KeywordScoringRow(
                        brief_keyword_id=kw.id,
                        keyword_id=kw.keyword_id,
                        intent=kw.intent,
                        volume=getattr(kw, "volume", None),
                        competitor_usage=kw.competitor_usage,
                        cosine_similarity=kw.cosine_similarity,
                        kd=kw.kd,
                    )
                )

            # use shared pure function (this internally calls calculate_* too)
            results: list[KeywordScoringResult] = compute_scores(
                rows=rows,
                primary_intent=primary_intent,
                weights_raw=weights,  # already normalized, but re-normalization is a no-op
            )

            scored_keywords: list[
                tuple[int, float, float | None, float | None, float | None]
            ] = []
            total_keywords = len(results)
            processed = total_keywords
            updated = total_keywords
            debug_samples: list[dict[str, str]] = []

            # convert results into the exact tuple format used later for DB updates
            for res in results:
                scored_keywords.append(
                    (
                        res.brief_keyword_id,
                        res.score,
                        res.rankability_score,
                        res.opportunity_score,
                        res.strategic_fit_score,
                    )
                )

            # Collect debug samples for the first few keywords (same logging semantics)
            for res in results[:10]:
                kw = keyword_by_id[res.brief_keyword_id]
                keyword_text = keyword_texts.get(kw.keyword_id, f"ID: {kw.keyword_id}")

                debug_samples.append(
                    {
                        "keyword": keyword_text,
                        "intent_score": f"{res.intent_score} × {weights[0]} = {res.intent_score * weights[0]:.4f}",
                        "volume_score": (
                            f"{res.volume_score:.4f} × {weights[1]} = {res.volume_score * weights[1]:.4f}"
                            if res.volume_score is not None
                            else "N/A"
                        ),
                        "gap_score": f"{res.gap_score} × {weights[2]} = {res.gap_score * weights[2]:.4f}",
                        "similarity_score": (
                            f"{res.similarity_score:.4f} × {weights[3]} = {res.similarity_score * weights[3]:.4f}"
                        ),
                        "final_score": f"{res.score:.4f}",
                        "rankability_score": (
                            f"{res.rankability_score:.4f}"
                            if res.rankability_score is not None
                            else "N/A"
                        ),
                        "opportunity_score": (
                            f"{res.opportunity_score:.4f}"
                            if res.opportunity_score is not None
                            else "N/A"
                        ),
                        "strategic_fit_score": (
                            f"{res.strategic_fit_score:.4f}"
                            if res.strategic_fit_score is not None
                            else "N/A"
                        ),
                    }
                )

            # Log debug samples
            if debug_samples:
                logger.info("===== Keyword Scoring Samples =====")
                for sample in debug_samples:
                    logger.info(f"\nKeyword: {sample['keyword']}")
                    logger.info(f"  Intent: {sample['intent_score']}")
                    logger.info(f"  Volume: {sample['volume_score']}")
                    logger.info(f"  Gap: {sample['gap_score']}")
                    logger.info(f"  Similarity: {sample['similarity_score']}")
                    logger.info(f"  Final: {sample['final_score']}")

            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=50,
                    task_name="keyword_scoring",
                    metadata={"processed": processed, "updated": updated},
                )

            # Step 3: Update scores in database - use batch updates for efficiency
            # First, reset suggested flags for non-manual suggestions
            async with session.begin():
                stmt_up = (
                    update(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id, BriefKeyword.ai_suggested.is_(True))
                    .values(suggested=False, ai_suggested=False)
                )
                await session.execute(stmt_up)

            batch_size = 50
            for i in range(0, len(scored_keywords), batch_size):
                batch = scored_keywords[i : i + batch_size]

                async with session.begin():
                    for (
                        keyword_id,
                        score,
                        rankability_score,
                        opportunity_score,
                        strategic_fit_score,
                    ) in batch:
                        stmt_up = (
                            update(BriefKeyword)
                            .where(BriefKeyword.id == keyword_id)
                            .values(
                                score=score,
                                rankability_score=rankability_score,
                                opportunity_score=opportunity_score,
                                strategic_fit_score=strategic_fit_score,
                                updated_at=datetime.now(UTC),
                            )
                        )
                        await session.execute(stmt_up)

            # Update progress to 75%
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=75, task_name="keyword_scoring"
                )

            # Step 4: Mark top 100 keywords as suggested
            async with session.begin():
                stmt_bk = (
                    select(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id)
                    .order_by(BriefKeyword.score.desc())
                    .limit(suggestion_count)
                )
                result_bk = await session.execute(stmt_bk)
                top_keywords = result_bk.scalars().all()

                top_ids = [k.id for k in top_keywords]

                # Use batch update for suggested keywords
                if top_ids:
                    stmt_up = (
                        update(BriefKeyword)
                        .where(BriefKeyword.id.in_(top_ids))
                        .values(suggested=True, ai_suggested=True, updated_at=datetime.now(UTC))
                    )
                    await session.execute(stmt_up)

            # Step 5: Update document metadata
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    metadata = document.analysis_metadata or {}
                    metadata.update(
                        {
                            "keyword_scoring_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_scoring_stats": {
                                "total_keywords": total_keywords,
                                "processed": processed,
                                "updated": updated,
                                "suggested": len(top_keywords),
                            },
                        }
                    )
                    document.analysis_metadata = metadata

            # Update task status to completed
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="keyword_scoring",
                    metadata={
                        "total": total_keywords,
                        "processed": processed,
                        "updated": updated,
                        "suggested": len(top_keywords),
                    },
                )

            logger.info(
                f"✅ Successfully scored {processed} keywords for document {document_id}, updated {updated}, suggested {len(top_keywords)}"
            )

            return {
                "status": "success",
                "total_keywords": total_keywords,
                "processed": processed,
                "updated": updated,
                "suggested": len(top_keywords),
            }

    except Exception as e:
        error_msg = f"Error scoring keywords for document {document_id}: {str(e)}"
        logger.error(error_msg)

        # Update task status to failed
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Let ARQ handle retries for database errors using its built-in mechanism
        if isinstance(e, SQLAlchemyError) or "deadlock" in str(e).lower():
            raise

        return {"status": "error", "message": error_msg}


async def get_keywords_to_process(
    session: AsyncSession,
    document_id: int,
    keyword_ids: Sequence[int] | None = None,
    *,
    is_brief_keyword: bool = False,
    only_without_intent: bool = False,
    log_context: str | None = None,
) -> tuple[Document, Sequence[tuple[BriefKeyword, str]]]:
    """Fetch (BriefKeyword, Keyword.keyword_text) rows for a given brief.

    Arguments:
        session: Async SQLAlchemy session.
        document_id: ID of the document whose keywords will be fetched.
        keyword_ids: Optional list of IDs to filter by.
        is_brief_keyword: If True, `keyword_ids` are BriefKeyword.id values.
                          If False, `keyword_ids` are Keyword.id values.
        include_deleted: If True, does not filter out BriefKeyword.is_deleted == False.
        only_without_intent: If True, filters BriefKeyword.intent IS NULL.
        require_focus_keyword: If True, raises if brief.focus_keyword is missing.
        log_context: Optional label added to the info log line.

    Returns:
        (document, keywords) where:
          - document is the Document ORM instance
          - keywords is a list of tuples: (BriefKeyword, keyword_text)
    """
    async with session.begin():
        # 1) Document
        document = await session.get(Document, document_id)
        if not document:
            raise ValueError(f"Document {document_id} not found")

        # 2) Base query
        query = (
            select(BriefKeyword, Keyword.keyword_text)
            .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
            .where(BriefKeyword.document_id == document_id)
        )

        query = query.where(BriefKeyword.is_deleted.is_(False))

        if only_without_intent:
            query = query.where(BriefKeyword.intent.is_(None))

        # 3) Optional filtering by IDs
        if keyword_ids:
            if is_brief_keyword:
                query = query.where(BriefKeyword.id.in_(keyword_ids))
            else:
                query = query.where(BriefKeyword.keyword_id.in_(keyword_ids))

        # 4) Execute
        result = await session.execute(query)
        keywords_to_process = result.tuples().all()

        if log_context:
            logger.info(
                "Found {} keywords to process for {}",
                len(keywords_to_process),
                log_context,
            )

        return document, keywords_to_process


async def get_keyword_embeddings(
    ctx: MutableMapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = True,
) -> dict[str, Any]:
    """Get keyword embeddings and calculate cosine similarity to focus keyword.

    This function:
    1. Gets embeddings for all keywords
    2. Gets embedding for focus keyword
    3. Calculates cosine similarity between each keyword and the focus keyword
    4. Updates the database with similarity scores

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate embeddings even if they already exist
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword embeddings for document {document_id}, force={force}")

    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)

        # Initialize Redis for task status tracking
        redis = ctx.get("redis")
        task_key = f"task:document_{document_id}:embeddings"

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="embeddings"
            )

        # Skip if embeddings already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.cosine_similarity.isnot(None)
                    )
                    result_ec = await session.execute(stmt_ec)
                    embedded_count = result_ec.scalar_one()

                    if embedded_count > 0:
                        logger.info(
                            f"Keywords already have embeddings for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="embeddings",
                                result="Keywords already have embeddings",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have embeddings for document {document_id}",
                        }

        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            brief: Brief | None
            # Step 1: Query data with a short transaction
            brief, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids=keyword_ids,
                is_brief_keyword=is_brief_keyword,  # ids are BriefKeyword.id
                log_context="embeddings",
            )

            if (focus_keyword := brief.focus_keyword) is None:
                raise ValueError(f"No focus keyword found for document {document_id}")

            # Get keywords to process
            query = (
                select(BriefKeyword, Keyword.keyword_text)
                .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                .where(BriefKeyword.document_id == document_id)
            )

            # Filter by keyword_ids if provided
            if keyword_ids:
                broad_query = query
                if is_brief_keyword:
                    query = broad_query.where(BriefKeyword.id.in_(keyword_ids))
                    result = await session.execute(query)
                    keywords_to_process = result.all()
                else:
                    query = broad_query.where(BriefKeyword.keyword_id.in_(keyword_ids))
                    result = await session.execute(query)
                    keywords_to_process = result.all()

            else:
                result = await session.execute(query)
                keywords_to_process = result.all()

            await session.commit()

            logger.info(
                f"Found {len(keywords_to_process)} keywords to process for embeddings"
            )

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="embeddings",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for document {document_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="embeddings",
                        result="No keywords found",
                    )
                return {"status": "warning", "message": "No keywords found"}

            # Step 2: Process embeddings
            # Extract keyword texts and create mapping
            keyword_texts = [kw_text for _, kw_text in keywords_to_process]
            keyword_map = {kw_text: brief_kw for brief_kw, kw_text in keywords_to_process}

            # Create embedding request
            request = KeywordEmbeddingRequest(keywords=keyword_texts, focus_keyword=focus_keyword)

            # Get embeddings and similarity scores
            logger.info(f"Getting embeddings for {len(keyword_texts)} keywords")
            response = await ai_service.get_keyword_embeddings(request)

            if response.error:
                error_msg = f"Error getting embeddings: {response.error}"
                logger.error(error_msg)
                if redis:
                    await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)
                return {"status": "error", "message": error_msg}

            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=50, task_name="embeddings"
                )

            # Step 3: Update keywords with similarity scores
            updated = 0

            # Process in smaller batches to avoid long transactions
            batch_size = 50
            similarity_scores = response.similarity_scores

            for i in range(0, len(keyword_texts), batch_size):
                batch_texts = keyword_texts[i : i + batch_size]
                batch_scores = similarity_scores[i : i + batch_size] if i < len(similarity_scores) else []

                if len(batch_scores) != len(batch_texts):
                    logger.warning(f"Score length mismatch: got {len(batch_scores)}, expected {len(batch_texts)}")
                    # Pad with zeros if needed
                    batch_scores.extend([0.0] * (len(batch_texts) - len(batch_scores)))

                try:
                    async with session.begin():
                        for idx, keyword_text in enumerate(batch_texts):
                            if idx >= len(batch_scores):
                                break

                            score = batch_scores[idx]
                            brief_keyword = keyword_map.get(keyword_text)

                            if brief_keyword is not None:
                                brief_keyword.cosine_similarity = float(score)
                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                updated += 1
                except Exception as batch_error:
                    logger.error(f"Error updating batch of embeddings: {str(batch_error)}")
                    # Continue with next batch instead of failing entire process

            # Update brief metadata
            async with session.begin():
                if (brief := await session.get(Brief, document_id)) is not None:
                    brief.analysis_metadata = {
                        **(brief.analysis_metadata or {}),
                        "embeddings_completed_at": datetime.now(UTC).isoformat(),
                        "embeddings_stats": {
                            "keywords_processed": len(keyword_texts),
                            "keywords_updated": updated,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="embeddings",
                    metadata={"processed": len(keyword_texts), "updated": updated},
                )

            logger.info(
                f"Completed embeddings for document {document_id}: {updated}/{len(keyword_texts)} keywords updated"
            )
            return {"status": "success", "keywords_processed": len(keyword_texts), "keywords_updated": updated}

    except Exception as e:
        error_msg = f"Error processing keyword embeddings: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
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


async def get_keyword_data_from_semrush(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = False,
) -> dict[str, Any]:
    """Get keyword data from SEMrush API for difficulty and volume.

    This function enriches keywords with SEMrush data including:
    - Search volume
    - Keyword difficulty
    - CPC
    - Competition

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate data even if it already exists
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(
        f"Getting keyword data from SEMrush for document {document_id}, force={force}"
    )

    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get("semrush_service")
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}

        # Initialize Redis for task status tracking
        redis = ctx.get("redis")
        assert isinstance(redis, ArqRedis), "Redis instance is not available in the context"
        task_key = f"task:document_{document_id}:semrush_data"

        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="semrush_data"
            )

        # Skip if data already exists and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    # Check BriefKeyword table specifically for volume and kd
                    stmt_bkc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id,
                        or_(BriefKeyword.volume.isnot(None), BriefKeyword.kd.isnot(None)),
                    )
                    result_bkc = await session.execute(stmt_bkc)
                    brief_keyword_count = result_bkc.scalar_one()

                    # Check Keyword table as a fallback
                    stmt_kc = (
                        select(func.count(Keyword.id))
                        .join(BriefKeyword)
                        .where(
                            BriefKeyword.document_id == document_id, or_(Keyword.volume.isnot(None), Keyword.kd.isnot(None))
                        )
                    )
                    result_kc = await session.execute(stmt_kc)
                    keyword_count = result_kc.scalar_one()

                    logger.info(
                        f"Document {document_id} has {brief_keyword_count} BriefKeywords and {keyword_count} Keywords with existing SEMrush data"
                    )

                    if brief_keyword_count > 0 and keyword_count > 0:
                        logger.info(
                            f"Keywords already have SEMrush data for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="semrush_data",
                                result="Keywords already have SEMrush data",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have SEMrush data for document {document_id}",
                        }
        else:
            logger.info(
                f"Force=True provided, will update SEMrush data even if it already exists for document {document_id}"
            )

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            document: Document | None
            document, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids,
                is_brief_keyword=True,
                log_context="SEMrush data",
            )
            document = None
            keywords_to_process = []

            async with session.begin():
                # Get the document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasCountry):
                    raise ValueError(
                        f"Document {document_id} does not have country requirement"
                    )

                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id, BriefKeyword.is_deleted == False)
                )

                # Filter by keyword_ids if provided
                if keyword_ids:
                    broad_query = query
                    if is_brief_keyword:
                        query = broad_query.where(BriefKeyword.id.in_(keyword_ids))
                        result = await session.execute(query)
                        keywords_to_process = result.all()
                    else:
                        query = broad_query.where(
                            BriefKeyword.keyword_id.in_(keyword_ids)
                        )
                        result = await session.execute(query)
                        keywords_to_process = result.all()
                else:
                    result = await session.execute(query)
                    keywords_to_process = result.all()

                logger.info(f"Found {len(keywords_to_process)} keywords to process for SEMrush data")

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="semrush_data",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for document {document_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="semrush_data",
                        result="No keywords found",
                    )
                return {"status": "warning", "message": "No keywords found"}

            # Process keywords in batches
            batch_size = settings.SEMRUSH_DATA_BATCH_SIZE if hasattr(settings, "SEMRUSH_DATA_BATCH_SIZE") else 50
            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Prepare keyword texts for API
            batches = build_keyword_batches_with_mapping(
                keywords_to_process=keywords_to_process,
                max_batch_size=batch_size,
                max_encoded_len=3500,  # 3500
            )

            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0

            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="semrush_data",
                    metadata={"batch_count": len(batches)},
                )

            # Process each batch with SEMrush API
            for batch_index, batch in enumerate(batches):
                try:
                    # Create request for this batch
                    request = SemrushKeywordDataRequest(
                        keywords=batch["keywords"],
                        database=document.country.value.lower(),
                        display_limit=len(batch["keywords"]),
                    )

                    # Make API call with circuit breaker
                    logger.info(
                        f"Calling SEMrush API for batch {batch_index + 1}/{len(batches)} ({len(batch['keywords'])} keywords)"
                    )
                    response = await semrush_service.get_keyword_data(request)

                    if response.error:
                        logger.error(f"SEMrush API error for batch {batch_index + 1}: {response.error}")
                        continue

                    if not response.data:
                        logger.warning(f"No data returned from SEMrush for batch {batch_index + 1}")
                        continue

                    # Log response data sample for debugging
                    sample_data = response.data[:2] if response.data and len(response.data) > 0 else []
                    logger.debug(f"SEMrush API response sample: {sample_data}")

                    # Update keywords with SEMrush data in a new transaction
                    batch_updates = 0
                    async with session.begin():
                        for keyword_data in response.data:
                            keyword_text = keyword_data.get("keyword")
                            if not keyword_text:
                                logger.warning(f"Missing keyword text in SEMrush response: {keyword_data}")
                                continue

                            # Get all brief_keywords that match this keyword text
                            brief_keywords = batch["mapping"].get(keyword_text, [])
                            if not brief_keywords:
                                logger.warning(f"No brief_keywords found for keyword text '{keyword_text}'")
                                continue

                            # Parse numeric values with error handling
                            volume = keyword_data.get("volume", None)
                            if isinstance(volume, str):
                                if volume == "0-10":
                                    volume = 5  # Use average for range
                                else:
                                    try:
                                        volume = int(volume.replace(",", ""))
                                    except (ValueError, AttributeError):
                                        logger.warning(f"Invalid volume format: {volume}")
                                        volume = None
                            elif isinstance(volume, (int, float)):
                                # Already a number, use as is
                                volume = int(volume)
                            else:
                                logger.warning(f"Unexpected volume type: {type(volume).__name__}, value: {volume}")
                                volume = None

                            kd = keyword_data.get("kd", None)
                            if isinstance(kd, str):
                                try:
                                    kd = float(kd.replace("%", ""))
                                except (ValueError, AttributeError):
                                    logger.warning(f"Invalid KD format: {kd}")
                                    kd = None
                            elif isinstance(kd, (int, float)):
                                # Already a number, use as is
                                kd = float(kd)
                            else:
                                logger.warning(f"Unexpected KD type: {type(kd).__name__}, value: {kd}")
                                kd = None

                            intents: str | None = keyword_data.get("intents", None) or None
                            if intents is not None:
                                # Semrush to internal
                                intent_map = {
                                    "0": "2",  # Commercial
                                    "2": "1",  # Informational
                                    "1": "0",  # Navigational
                                    "3": "3",  # Transactional"
                                }
                                intents = "".join(intent_map.get(ch, ch) for ch in intents)

                            # Debug logging
                            logger.debug(
                                f"Parsed values for '{keyword_text}': volume={volume}, kd={kd}, intents={intents}"
                            )

                            # Update each matching brief_keyword
                            for brief_keyword in brief_keywords:
                                # Track original values for logging
                                original_bk_volume = brief_keyword.volume
                                original_bk_kd = brief_keyword.kd
                                original_bk_intent = brief_keyword.intent

                                # Update the brief_keyword
                                brief_keyword.volume = volume
                                brief_keyword.kd = kd
                                brief_keyword.intent = intents or original_bk_intent

                                # Debug info about the update
                                logger.debug(
                                    f"Updating BriefKeyword {brief_keyword.id}: volume {original_bk_volume} -> {volume}, kd {original_bk_kd} -> {kd}, intents {original_bk_intent} -> {brief_keyword.intent}"
                                )

                                try:
                                    # Also update the global Keyword table record
                                    keyword_id = brief_keyword.keyword_id
                                    keyword = await session.get(Keyword, keyword_id)
                                    if keyword:
                                        original_k_volume = keyword.volume
                                        original_k_kd = keyword.kd
                                        original_k_intent = keyword.intent

                                        keyword.volume = volume
                                        keyword.kd = kd
                                        keyword.intent = intents or original_k_intent
                                        session.add(keyword)

                                        logger.debug(
                                            f"Updated Keyword record {keyword_id}: volume {original_k_volume} -> {volume}, kd {original_k_kd} -> {kd}, intents {original_k_intent} -> {keyword.intent}"
                                        )
                                    else:
                                        logger.warning(f"Keyword {keyword_id} not found when updating SEMrush data")
                                except Exception as keyword_err:
                                    logger.error(f"Error updating Keyword record: {str(keyword_err)}")

                                # Add any additional fields if present in the response
                                if "cpc" in keyword_data:
                                    try:
                                        brief_keyword.cpc = float(keyword_data.get("cpc", "0").replace("$", ""))
                                    except (ValueError, AttributeError):
                                        brief_keyword.cpc = 0

                                if "competition" in keyword_data:
                                    try:
                                        brief_keyword.competition = float(keyword_data.get("competition", "0"))
                                    except (ValueError, AttributeError):
                                        brief_keyword.competition = 0

                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                batch_updates += 1

                    # Log explicit confirmation of the batch updates
                    logger.info(f"Successfully updated {batch_updates} keywords in batch {batch_index + 1}")
                    successful += batch_updates

                    # Update processed count and progress
                    processed += len(batch["keywords"])
                    progress = min(20 + (70 * processed // total_keywords), 90)

                    if redis:
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            progress=progress,
                            task_name="semrush_data",
                            metadata={"processed": processed, "total": total_keywords, "successful": successful},
                        )

                    # Add delay between batches to avoid rate limits
                    if batch_index < len(batches) - 1:
                        await asyncio.sleep(1)
                    else:
                        # Add a longer delay before processing the last batch (often smaller)
                        logger.info(
                            f"Adding extra delay before processing final batch of {len(batch['keywords'])} keywords"
                        )
                        await asyncio.sleep(2)

                except Exception as batch_error:
                    error_msg = str(batch_error)
                    logger.error(f"Error processing batch {batch_index + 1}: {error_msg}")

                    # Check for specific error types that might be more actionable
                    if "rate limit" in error_msg.lower() or "quota" in error_msg.lower():
                        logger.warning("SEMrush API rate limit or quota exceeded. Adding extra delay and continuing.")
                        await asyncio.sleep(3)  # Add longer delay for rate limits
                    elif "timeout" in error_msg.lower():
                        logger.warning("SEMrush API timeout. Adding extra delay and continuing.")
                        await asyncio.sleep(2)  # Add delay for timeouts

                    # Continue with next batch instead of failing entire process

            # Verify updates were successful by querying the database
            async with session.begin():
                # Check BriefKeyword table
                stmt_bkc = select(func.count(BriefKeyword.id)).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.volume.isnot(None), BriefKeyword.kd.isnot(None)
                )
                result_bkc = await session.execute(stmt_bkc)
                final_brief_keyword_count = result_bkc.scalar_one()

                # Check Keyword table
                stmt_kc = (
                    select(func.count(Keyword.id))
                    .join(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id, Keyword.volume.isnot(None), Keyword.kd.isnot(None))
                )
                result_kc = await session.execute(stmt_kc)
                final_keyword_count = result_kc.scalar_one()

                logger.info(
                    f"Final counts: {final_brief_keyword_count} BriefKeywords and {final_keyword_count} Keywords have SEMrush data"
                )

                # Update document metadata with completion status
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "semrush_data_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_data_stats": {
                            "total_keywords": total_keywords,
                            "processed": processed,
                            "successful": successful,
                            "final_brief_keyword_count": final_brief_keyword_count,
                            "final_keyword_count": final_keyword_count,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="semrush_data",
                    metadata={
                        "processed": processed,
                        "total": total_keywords,
                        "successful": successful,
                        "final_brief_keyword_count": final_brief_keyword_count,
                        "final_keyword_count": final_keyword_count,
                    },
                )

            logger.info(
                f"Completed SEMrush data enrichment for document {document_id}: {successful}/{total_keywords} keywords updated"
            )
            return {
                "status": "success",
                "keywords_processed": processed,
                "keywords_updated": successful,
                "brief_keywords_with_data": final_brief_keyword_count,
                "keywords_with_data": final_keyword_count,
            }

    except Retry:
        # For Retry exceptions, update status and re-raise
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="retry", error="Rate limit or timeout, retrying"
            )
        raise

    except Exception as e:
        error_msg = f"Error getting keyword data from SEMrush: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Check if it's a retryable error
        if any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"]):
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


async def get_related_keywords_semrush(
    ctx: Mapping[str, Any], document_id: int, force: bool = False
) -> dict[str, Any]:
    """Get related keywords from SEMrush with circuit breaker and optimized DB access.

    This function fetches related keywords based on the focus keyword
    and adds them to the brief's keywords.

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will fetch keywords even if they already exist

    Returns:
        dict[str, Any]: Information about the process result
    """
    logger.info(
        f"Getting related keywords from SEMrush for document {document_id}, force={force}"
    )

    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get("semrush_service")
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}

        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Skip if related keywords already exist and not forced
            if not force:
                async with session.begin():
                    stmt_ec = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.source == "semrush"
                    )
                    result_ec = await session.execute(stmt_ec)
                    existing_count = result_ec.scalar_one()

                    if existing_count > 0:
                        logger.info(
                            f"Related keywords already exist for document {document_id}, skipping (use force=True to override)"
                        )
                        return {"status": "skipped", "message": "Related keywords already exist"}

            # Get document information with a short transaction
            document = None
            async with session.begin():
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasCountry):
                    raise ValueError(
                        f"Document {document_id} does not have country requirement"
                    )

                # Log information about the document
                logger.info(
                    f"Processing SEMrush related keywords for document {document_id} with focus keyword '{document.focus_keyword}'"
                )

            # Create SEMrush request outside of transaction
            if not document.focus_keyword:
                logger.warning(f"No focus keyword found for document {document_id}")
                return {"status": "warning", "message": "No focus keyword found"}

            # Get related keywords
            request = SemrushKeywordRequest(
                keyword=document.focus_keyword,
                # country=document.country.value,
                database=document.country.value.lower(),
                keyword_count=(
                    settings.SEMRUSH_RELATED_KEYWORD_COUNT
                    if hasattr(settings, "SEMRUSH_RELATED_KEYWORD_COUNT")
                    else 200
                ),
            )

            # Make SEMrush API call with circuit breaker
            response = await semrush_service.get_related_keywords(request)
            if response.error:
                logger.error(f"SEMrush API error: {response.error}")
                return {"status": "error", "message": f"SEMrush API error: {response.error}"}

            # Process results and store keywords
            if not response.data:
                logger.warning("No related keywords found from SEMrush")
                return {"status": "warning", "message": "No related keywords found"}

            filtered_keywords = []
            for keyword_data in response.data:
                keyword_text = keyword_data.get("keyword")
                if any(brand.lower() in keyword_text.lower() for brand in settings.BRAND_NAMES):
                    continue
                filtered_keywords.append(keyword_data)

            logger.info(
                f"Filtered {len(response.data) - len(filtered_keywords)} branded keywords from semrush related keywords"
            )

            # get related questions
            request = SemrushKeywordRequest(
                keyword=document.focus_keyword,
                # country=document.country.value,
                database=document.country.value.lower(),
                keyword_count=(
                    settings.SEMRUSH_QUESTIONS_COUNT
                    if hasattr(settings, "SEMRUSH_QUESTIONS_COUNT")
                    else 20
                ),
            )

            # Make SEMrush API call with circuit breaker
            response = await semrush_service.get_related_questions(request)
            if response.error:
                logger.error(f"SEMrush API error for related questions: {response.error}")
                return {"status": "Error in related keywords: {response.error}"}

            # Process results and store keywords
            if not response.data:
                logger.warning("No related questions found from SEMrush")
                return {"status": "No related questions found from SEMrush"}

            filtered_questions = []
            for keyword_data in response.data:
                keyword_text = keyword_data.get("keyword")
                if any(brand.lower() in keyword_text.lower() for brand in settings.BRAND_NAMES):
                    continue
                filtered_questions.append(keyword_data)

            logger.info(
                f"Filtered {len(response.data) - len(filtered_questions)} branded keywords from semrush related questions"
            )

            filtered_keywords.extend(filtered_questions)

            # Use batch insertion for better performance
            keyword_ids = []

            # Process in batches to avoid DB transaction timeouts
            batch_size = 50
            for i in range(0, len(filtered_keywords), batch_size):
                batch = filtered_keywords[i : i + batch_size]

                try:
                    # Extract just the keyword texts from the response data
                    keyword_texts = [item.get("keyword") for item in batch if item.get("keyword")]

                    # Use optimized DB session for batch processing
                    batch_ids = await batch_insert_keywords(
                        db=session,
                        keywords=keyword_texts,
                        document_id=document_id,
                        language=document.language.value.lower(),
                        source="semrush",
                        ai_suggested=False,
                    )
                    keyword_ids.extend(batch_ids)
                except Exception as e:
                    logger.error(f"Error batch inserting SEMrush keywords: {str(e)}")
                    # Continue with next batch instead of failing entire process

            # Update BriefKeyword entries with proper source
            if keyword_ids:
                async with session.begin():
                    # Update in smaller batches
                    for i in range(0, len(keyword_ids), batch_size):
                        batch = keyword_ids[i : i + batch_size]
                        await session.execute(
                            update(BriefKeyword)
                            .where(BriefKeyword.document_id == document_id, BriefKeyword.keyword_id.in_(batch))
                            .values(source="semrush", updated_at=datetime.now(UTC))
                        )

            # Update document metadata in separate transaction
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "semrush_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_stats": {
                            "keywords_processed": len(response.data),
                            "keywords_stored": len(keyword_ids),
                        },
                    }

            logger.info(
                f"Successfully processed {len(keyword_ids)} related keywords from SEMrush for document {document_id}"
            )
            return {"status": "success", "keywords_processed": len(response.data), "keywords_stored": len(keyword_ids)}

    except Exception as e:
        error_msg = f"Error getting related keywords from SEMrush: {str(e)}"
        logger.error(error_msg)

        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)

        return {"status": "error", "message": error_msg}


@observe(name="get_all_keyword_intents", as_type="span")
async def get_keyword_intents(
    ctx: MutableMapping[str, Any],
    document_id: int,
    force: bool = False,
    keyword_ids: list[int] | None = None,
    is_brief_keyword: bool = False,
) -> dict[str, Any]:
    """Get keyword intents for a list of keywords using AI.

    This function analyzes keywords and classifies their intent:
    1 = Informational
    2 = Commercial
    3 = Transactional

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate intents even if they already exist
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)

    Returns:
        dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword intents for document {document_id}, force={force}")

    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)

        # Initialize Redis for task status tracking
        redis = ctx.get("redis")
        task_key = f"task:document_{document_id}:intents"

        # Initialize task status
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="running", progress=0, task_name="intents")

        # Skip if intents already exist and not forced
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    stmt_ic = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.intent.isnot(None)
                    )
                    result_ic = await session.execute(stmt_ic)
                    intent_count = result_ic.scalar_one()

                    if intent_count == 0:
                        logger.info(
                            f"Keywords already have intents for document {document_id}, skipping (use force=True to override)"
                        )

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="intents",
                                result="Keywords already have intents",
                            )

                        return {
                            "status": "skipped",
                            "message": f"Keywords already have intents for document {document_id}",
                        }

        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            document, keywords_to_process = await get_keywords_to_process(
                session,
                document_id,
                keyword_ids=keyword_ids,
                is_brief_keyword=True,
                only_without_intent=True,
                log_context="intent classification",
            )
            document = None
            keywords_to_process = []

            async with session.begin():
                # Get the document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasLanguage):
                    raise ValueError(
                        f"Document {document_id} does not have language requirement"
                    )

                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.intent.is_(None),  # Only process keywords without intent
                    )
                )

                # Filter by keyword_ids if provided
                if keyword_ids:
                    broad_query = query
                    if is_brief_keyword:
                        query = broad_query.where(BriefKeyword.id.in_(keyword_ids))
                        result = await session.execute(query)
                        keywords_to_process = result.all()
                    else:
                        query = broad_query.where(
                            BriefKeyword.keyword_id.in_(keyword_ids)
                        )
                        result = await session.execute(query)
                        keywords_to_process = result.all()

                else:
                    result = await session.execute(query)
                    keywords_to_process = result.all()

                logger.info(f"Found {len(keywords_to_process)} keywords to process for intent classification")

            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="intents",
                    metadata={"keyword_count": len(keywords_to_process)},
                )

            # Early return if no keywords to process
            if not keywords_to_process:
                logger.info(
                    f"No keywords need intent classification for document {document_id}"
                )
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="intents",
                        result="No keywords need classification",
                    )
                return {"status": "success", "message": "No keywords need classification"}

            # Step 2: Process keywords in batches
            batch_size = 50  # Process up to 100 keywords at once
            total_keywords = len(keywords_to_process)
            processed = 0
            updated = 0
            INTENT_CONCURRENCY = 5

            sem = asyncio.Semaphore(INTENT_CONCURRENCY)

            async def fetch_intents_for_batch(
                batch_index: int, batch: Sequence[Row[tuple[BriefKeyword, str]]]
            ) -> tuple[
                int,
                Sequence[Row[tuple[BriefKeyword, str]]],
                dict[str, BriefKeyword],
                KeywordIntentResponse | None,
            ]:
                """Only talks to the LLM and returns what we need to update later.

                No DB access here to avoid sharing the session concurrently.
                """
                keyword_texts = [kw_text for _, kw_text in batch]
                keyword_map = {kw_text: brief_kw for brief_kw, kw_text in batch}

                request = KeywordIntentRequest(
                    keywords=keyword_texts,
                    language=document.language.value,
                )

                async with sem:
                    try:
                        logger.info(
                            f"[batch {batch_index}] Getting intents for {len(keyword_texts)} keywords"
                        )
                        response = await ai_service.get_keyword_intents(request)
                        if response.error:
                            logger.error(
                                f"[batch {batch_index}] Error getting intents: {response.error}"
                            )
                            return batch_index, batch, keyword_map, None
                        return batch_index, batch, keyword_map, response
                    except Exception as e:
                        logger.error(
                            f"[batch {batch_index}] Error processing intent batch: {e}"
                        )
                        return batch_index, batch, keyword_map, None

            # 1) Schedule all LLM calls in parallel (with concurrency limit)
            tasks = []
            for idx, i in enumerate(range(0, total_keywords, batch_size)):
                batch = cast(
                    Sequence[Row[tuple[BriefKeyword, str]]],
                    keywords_to_process[i : i + batch_size],
                )
                tasks.append(asyncio.create_task(fetch_intents_for_batch(idx, batch)))

            # gather keeps order, but we also return batch_index just in case
            results: list[
                tuple[
                    int,
                    Sequence[Row[tuple[BriefKeyword, str]]],
                    dict[str, BriefKeyword],
                    KeywordIntentResponse | None,
                ]
            ] = await asyncio.gather(*tasks)

            # 2) Apply DB updates & progress **sequentially**
            #    (safe to reuse the same session)
            for batch_index, batch, keyword_map, response in results:
                if not response:
                    # LLM call failed; skip this batch
                    processed += len(batch)
                    continue

                keyword_texts = [kw_text for _, kw_text in batch]

                if len(response.intents) != len(keyword_texts):
                    logger.debug(response)
                    logger.warning(
                        f"[batch {batch_index}] Intent response length mismatch: "
                        f"got {len(response.intents)}, expected {len(keyword_texts)}"
                    )
                    # still try to process what we have

                # Update keywords with intents in a transaction
                async with session.begin():
                    for keyword_intent_resp in response.intents:
                        keyword_text = keyword_intent_resp.keyword
                        intents = keyword_intent_resp.intents
                        brief_keyword = keyword_map.get(keyword_text)
                        if brief_keyword and intents:
                            filtered_intents = [
                                intent for intent in intents if intent in range(0, 4)
                            ]
                            intent_value = "".join(str(x) for x in filtered_intents)
                            brief_keyword.intent = intent_value or "0"  # Default to "0"
                            brief_keyword.updated_at = datetime.now(UTC)
                            session.add(brief_keyword)
                            updated += 1

                # Update processed count
                processed += len(batch)

                # Update progress
                progress = min(10 + (80 * processed // total_keywords), 90)
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=progress,
                        task_name="intents",
                        metadata={
                            "processed": processed,
                            "updated": updated,
                            "total": total_keywords,
                        },
                    )

            # Update document metadata with completion information
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    document.analysis_metadata = {
                        **(document.analysis_metadata or {}),
                        "intent_classification_completed_at": datetime.now(
                            UTC
                        ).isoformat(),
                        "intent_classification_stats": {
                            "keywords_processed": processed,
                            "keywords_updated": updated,
                        },
                    }

            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="intents",
                    metadata={"processed": processed, "updated": updated},
                )

            logger.info(
                f"Completed intent classification for document {document_id}: {updated}/{processed} keywords updated"
            )
            return {"status": "success", "keywords_processed": processed, "keywords_updated": updated}

    except Exception as e:
        error_msg = f"Error classifying keyword intents: {str(e)}"
        logger.error(error_msg)

        # Update status to error if Redis is available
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

        # Initialize task status tracking
        redis = ctx.get("redis")
        assert isinstance(redis, ArqRedis), "Redis connection not found in context"
        task_key = f"task:document_{document_id}:seed_keywords"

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


async def populate_keyword_data(
    ctx: Mapping[str, Any], document_id: int, brief_keyword_ids: list[int]
) -> dict[str, Any]:
    """Populate keyword data for a brief with given keywords.

    Args:
        ctx: ARQ worker context
        document_id: ID of the document
        keyword_ids: List of keyword IDs to process

    Returns:
        dict with status and message
    """
    logger.info(
        f"Getting keyword data for document {document_id} for brief keywords {brief_keyword_ids}"
    )
    try:
        redis = ctx.get("redis")
        assert isinstance(redis, ArqRedis), "Redis connection not found in context"
        keyword_list_hash = hashlib.md5(
            (str(document_id) + str(brief_keyword_ids)).encode()
        ).hexdigest()
        task_key = (
            f"task:document_{document_id}:populate_keyword_data:{keyword_list_hash}"
        )
        if redis:
            await update_task_status(
                redis=redis, task_key=task_key, status="running", progress=0, task_name="populate_keyword_data"
            )

        async with optimized_transaction_pattern() as session:
            document = await session.get(Document, document_id)
            if not document:
                raise ValueError(f"Document {document_id} not found")

            data_jobs = []
            semrush_data_job_id = get_deterministic_job_id(
                "get_keyword_data_from_semrush",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(semrush_data_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing SEMrush data job for document {document_id}")
                job = await redis.enqueue_job(
                    "get_keyword_data_from_semrush",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=semrush_data_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual SEMrush data job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual SEMrush data job already running with status: {job_status}")

            intent_job_id = get_deterministic_job_id(
                "get_keyword_intents",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(intent_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing intent job for document {document_id}")
                job = await redis.enqueue_job(
                    "get_keyword_intents",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=intent_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual intent job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual intent job already running with status: {job_status}")

            embedding_job_id = get_deterministic_job_id(
                "get_keyword_embeddings",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(embedding_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(f"Enqueuing embedding job for document {document_id}")
                job = await redis.enqueue_job(
                    "get_keyword_embeddings",
                    document_id,
                    force=True,
                    keyword_ids=brief_keyword_ids,
                    is_brief_keyword=True,
                    _queue_name=queue_name,
                    _job_id=embedding_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual embedding job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual embedding job already running with status: {job_status}")

            competitor_usage_count_job_id = get_deterministic_job_id(
                "calculate_competitor_usage_and_gap",
                document_id,
                f"manual_addition_{keyword_list_hash}",
            )
            job_status = await get_job_status_safely(competitor_usage_count_job_id, redis)

            if job_status not in ["queued", "in_progress"]:
                logger.info(
                    f"Enqueuing competitor usage count job for document {document_id}"
                )
                job = await redis.enqueue_job(
                    "calculate_competitor_usage_and_gap",
                    document_id,
                    force=True,
                    _queue_name=queue_name,
                    _job_id=competitor_usage_count_job_id,
                )

                if job:
                    data_jobs.append(job)
                else:
                    logger.info(
                        f"manual competitor usage count job already queued for document {document_id}"
                    )
            else:
                logger.info(f"manual competitor usage count job already running with status: {job_status}")

            if data_jobs:
                try:
                    batch_results = await get_batch_job_results(
                        jobs=data_jobs,
                        batch_size=5,
                        timeout_per_batch=300,
                        default_value={"status": "timeout", "message": "Job timed out"},
                    )
                    # Count completed jobs
                    completed = sum(
                        1
                        for result in batch_results
                        if not isinstance(result, Exception)
                        and not (isinstance(result, dict) and result.get("status") == "timeout")
                    )
                    failed = len(batch_results) - completed

                    if failed > 0:
                        logger.warning(f"Completed {completed} jobs with {failed} failures")
                    else:
                        logger.info(f"Successfully completed all {completed} extraction jobs")
                except Exception as e:
                    logger.error(f"Error waiting for manual data jobs: {str(e)}")

            try:
                scoring_job_id = get_deterministic_job_id(
                    "score_keywords",
                    document_id,
                    f"manual_addition_{keyword_list_hash}",
                )
                job_status = await get_job_status_safely(scoring_job_id, redis)

                if job_status not in ["queued", "in_progress"]:
                    job = await redis.enqueue_job(
                        "score_keywords", document_id, force=True, _queue_name=queue_name, _job_id=scoring_job_id
                    )
                    if job:
                        logger.info(f"Waiting for keyword scoring for document {document_id}")
                        try:
                            result = await wait_for_job_with_timeout(
                                job, timeout=180, default_value={"status": "timeout"}
                            )
                            if result and isinstance(result, dict) and result.get("status") == "success":
                                logger.info(
                                    f"Keyword scoring completed for document {document_id}"
                                )
                            else:
                                logger.warning(f"Keyword scoring task completed with result: {result}")
                        except Exception as e:
                            logger.error(f"Error waiting for keyword scoring job: {str(e)}")
                    else:
                        logger.info(
                            f"Keyword scoring job already queued for document {document_id}"
                        )

                else:
                    logger.info(f"Keyword scoring job already running with status: {job_status}")
            except Exception as e:
                logger.error(f"Error waiting for keyword scoring job: {str(e)}")
        async with optimized_transaction_pattern() as session:
            async with session.begin():
                # Update added keywords status to completed
                stmt_uk = (
                    update(BriefKeyword)
                    .where(
                        BriefKeyword.document_id == document_id,
                        BriefKeyword.id.in_(brief_keyword_ids),
                        BriefKeyword.status != "completed",
                    )
                    .values(status="completed", updated_at=datetime.now(UTC))
                )
                result_uk = await session.execute(stmt_uk)
                logger.info(
                    f"Updated {result_uk.rowcount} manually added keywords to completed status"
                )
        logger.info(f"Successfully populated added keywords for document {document_id}")
        return {"status": "success"}

    except Exception as e:
        error_msg = f"Error populating added keywords: {str(e)}"
        logger.error(error_msg)
        return {"status": "error", "message": error_msg}


async def add_manual_keywords_for_focus_keyword(
    document_id: int,
    focus_keyword_text: str,
) -> None:
    """Add manually added keywords to the given document based on other documents that have the same primary focus
    keyword.

    Rules:
    - Do NOT take keywords from this document itself.
    - If the same keyword appears in multiple BriefKeyword rows across those
      documents, only use the latest one (by BriefKeyword.id).
    """
    logger.info(
        f"Adding previously manually added keywords for focus keyword '{focus_keyword_text}' to document {document_id}",
    )

    async with optimized_transaction_pattern() as session:
        # 1) Load document and ensure it has a language
        document = await session.get(Document, document_id)
        if not document or not isinstance(document, HasLanguage):
            raise ValueError(
                f"Document with id {document_id} not found or has no language"
            )

        BK = BriefKeyword
        KW = Keyword

        # 2) Build an EXISTS condition that checks whether the document
        #     of a given BriefKeyword has the focus keyword as primary.
        bk_focus = aliased(BriefKeyword, name="bk_focus")
        kw_focus = aliased(Keyword, name="kw_focus")

        focus_exists = (
            select(1)
            .select_from(bk_focus)
            .join(kw_focus, bk_focus.keyword_id == kw_focus.id)
            .where(
                bk_focus.document_id == BK.document_id,
                bk_focus.is_primary.is_(True),
                kw_focus.keyword_text == focus_keyword_text,
            )
            .correlate(BK)
            .exists()
        )

        # 3) Subquery:
        #    - Take all manual_addition BriefKeywords from *other* documents
        #      (document_id != current one)
        #    - Only from documents that have the primary focus keyword
        #    - Use row_number() over keyword_text ordered by BK.id desc
        #      so rn = 1 is the "latest" row for that keyword.
        subq = (
            select(
                KW.keyword_text,
                func.row_number()
                .over(
                    partition_by=KW.keyword_text,
                    order_by=BK.id.desc(),
                )
                .label("rn"),
            )
            .select_from(BK)
            .join(KW, BK.keyword_id == KW.id)
            .where(
                BK.source == "manual_addition",
                BK.document_id != document_id,  # never pull from the current document
                focus_exists,  # only docs with the same primary focus keyword
            )
        ).subquery()

        # 4) Take only the latest keyword_text per keyword (rn == 1)
        stmt = select(subq.c.keyword_text).where(subq.c.rn == 1)
        result = await session.execute(stmt)
        manual_keywords = result.scalars().all()

        if not manual_keywords:
            logger.info(
                f"No manually added keywords found for focus keyword '{focus_keyword_text}' (other documents only)",
            )
            return

        # 5) Insert these keywords into the current document
        await store_keywords_in_database(
            keywords=list(manual_keywords),
            document_id=document_id,
            snapshot_id=None,
            source="manual_addition",
            language=document.language.value.lower() if document.language else "de",
        )

        logger.info(
            f"Successfully added {len(manual_keywords)} manually added keywords for focus keyword '{focus_keyword_text}' to document {document_id}",
        )
