"""
Graph-based keyword extraction tasks for AI Marketing Suite.

This module provides the following key workflows:
1. AI-powered keyword extraction from content
2. Keyword data enrichment (intents, embeddings, SEMrush data)
3. Keyword scoring and analysis
4. Competitor keyword usage analysis
5. Graph-compatible task functions

This implementation optimizes database access patterns, provides proper progress
tracking, and integrates with the graph-based task orchestration system.
"""

import asyncio
import re
import json
from datetime import UTC, datetime
from typing import Any, Dict, List, Optional, Union, Tuple
import numpy as np

from arq.worker import Retry, Worker
from loguru import logger
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from redis.asyncio import Redis

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.core.utils.db_optimization import optimized_transaction_pattern, bulk_insert_with_conflict_handling
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.worker.utils import (
    get_tracked_pages, 
    get_deterministic_job_id, 
    batch_insert_keywords, 
    wait_for_job_with_timeout,
    get_job_status_safely,
    get_task_status_safely,
    diagnose_redis_key,
    get_batch_job_results
)
from src.app.core.utils.redis_helpers import (
    update_task_status,
    safe_hmset,
    safe_hgetall,
    safe_hset,
    is_valid_key_type
)

from src.app.models.seo import Brief, BriefKeyword, Keyword, PageSnapshot, TrackedPage
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
)

from src.app.services.ai_service import (
    AIService,
    KeywordEmbeddingRequest,
    KeywordExtractionRequest,
    KeywordGenerationRequest,
    KeywordIntentRequest,
    KeywordEmbeddingResponse,
    KeywordExtractionResponse,
    KeywordIntentResponse,
    KeywordGenerationResponse,
)

from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushService,
)

from src.app.services.serp_service import SerpApiKeywordRequest

from src.app.core.worker.constants import (
    MAX_RETRIES,
    RETRY_DELAY,
    HTTP_TIMEOUT,
    WAIT_TIMEOUT,
    queue_name,
    MAX_KEYWORDS
)

# We'll implement the following sections:
# 1. KeywordAIService class for AI operations
# 2. Core extraction functions
# 3. Storage and processing functions
# 4. Graph-compatible workflow functions
# 5. Unified entry points

class KeywordAIService:
    """Service for handling keyword-related AI operations directly in the keyword tasks module."""
    
    def __init__(self, worker_ctx=None):
        """Initialize the service with proper error handling and circuit breaker.
        
        Args:
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.worker_ctx = worker_ctx
        self.mock = settings.MOCK_API
        self.api_key = settings.OPENAI_API_KEY
        
        # Get or create AI service from worker context with circuit breaker
        self._ai_service = worker_ctx.get('ai_service') if worker_ctx else None
        
        if not self._ai_service:
            # Create a dedicated circuit breaker for keyword extraction
            extraction_circuit = worker_ctx.get('keyword_extraction_circuit') if worker_ctx else None
            if not extraction_circuit:
                extraction_circuit = CircuitBreaker(
                    name="openai-keyword-extraction",
                    failure_threshold=5,
                    recovery_timeout=30,
                    timeout=HTTP_TIMEOUT * 2  # Longer timeout for extractions
                )
                if worker_ctx:
                    worker_ctx['keyword_extraction_circuit'] = extraction_circuit
            
            # Create a general AI circuit breaker
            general_circuit = worker_ctx.get('ai_circuit') if worker_ctx else None
            if not general_circuit:
                general_circuit = CircuitBreaker(
                    name="openai-general",
                    failure_threshold=5,
                    recovery_timeout=30,
                    timeout=HTTP_TIMEOUT
                )
                if worker_ctx:
                    worker_ctx['ai_circuit'] = general_circuit
            
            # Initialize AI service with circuit breakers
            self._ai_service = AIService(
                api_key=self.api_key,
                mock=self.mock,
                extraction_circuit=extraction_circuit,
                general_circuit=general_circuit
            )
            
            # Store in worker context for reuse
            if worker_ctx:
                worker_ctx['ai_service'] = self._ai_service
    
    def _get_mock_keywords(self, request: KeywordExtractionRequest) -> KeywordExtractionResponse:
        """Generate mock keywords for testing.
        
        Args:
            request: Keyword extraction request
            
        Returns:
            KeywordExtractionResponse with mock data
        """
        mock_keywords = [
            "mock keyword 1",
            "mock keyword 2",
            "mock keyword 3"
        ]
        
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
            keywords=[{"keyword": "mock_generated_kw1", "intent": "1"}, {"keyword": "mock_generated_kw2", "intent": "2"}],
            error=None)

    def _get_mock_intents(self, request: KeywordIntentRequest) -> KeywordIntentResponse:
        """Generate mock intents for testing.
        
        Args:
            request: Keyword intent request
            
        Returns:
            KeywordIntentResponse with mock data
        """
        return KeywordIntentResponse(intents=['1']*len(request.keywords))

    def _get_mock_embeddings(self, request: KeywordEmbeddingRequest) -> KeywordEmbeddingResponse:
        """Generate mock embeddings for testing.
        
        Args:
            request: Keyword embedding request
            
        Returns:
            KeywordEmbeddingResponse with mock data
        """
        import numpy as np
        return KeywordEmbeddingResponse(similarity_scores=np.random.uniform(0, 1, len(request.keywords)).tolist())
    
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
                    use_extraction_circuit=True
                )
            except Exception as e:
                error_str = str(e).lower()
                # Enhanced logging for OpenAI errors
                logger.error(f"OpenAI API error details: {type(e).__name__}: {str(e)}")
                
                if not error_str or error_str.strip() == '':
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
                    if any(term in error_str for term in [
                        "connection", "network", "server", "unavailable",
                        "overloaded", "busy", "retry", "capacity"
                    ]):
                        logger.warning(f"Treating as retryable error: {error_str}")
                        raise Retry(defer=RETRY_DELAY * 1.5)
                    raise
                
            # Extract the keywords from the response with improved validation
            try:
                results = completion.choices[0].message.content
                
                # Check for signs of LLM "talking" instead of listing keywords
                explanation_phrases = [
                    "i'm unable to", "i can't", "i don't", "i cannot", 
                    "there is no", "here are", "based on", "sorry",
                    "unable to access", "could not access", "as requested",
                    "here is a list", "i've extracted", "i have extracted"
                ]
                
                # Check if the response looks like prose/explanation rather than keywords
                if any(phrase in results.lower() for phrase in explanation_phrases):
                    logger.warning(f"LLM appears to be 'talking' instead of listing keywords: {results[:100]}...")
                    if request.focus_keyword:
                        # Generate fallback keywords based on focus keyword
                        logger.info(f"Using focus keyword to generate fallback keywords")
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
                    logger.warning(f"Filtered out {len(keywords) - len(filtered_keywords)} keywords that look like sentences")
                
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
                return KeywordExtractionResponse(
                    keywords=[],
                    error=f"Failed to parse AI response: {str(e)}"
                )

        except Retry:
            raise
        except Exception as e:
            # More detailed error message with error type
            error_msg = f"OpenAI API error: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            
            # Check for empty error message
            if not str(e) or str(e).strip() == '':
                logger.warning("Empty error string detected, treating as temporary service issue")
                raise Retry(defer=RETRY_DELAY * 2)
            
            # Check for various timeout and network related errors that should be retried
            error_str = str(e).lower()
            if any(term in error_str for term in [
                "rate", "timeout", "timed out", "connection", "network", 
                "server", "unavailable", "overloaded", "busy", "retry", 
                "limit", "quota", "capacity"
            ]):
                logger.warning(f"Retryable error detected: {error_str}")
                # Use exponential backoff for network issues
                raise Retry(defer=RETRY_DELAY * 2)
                
            # For other errors, just return the error in the response
            return KeywordExtractionResponse(keywords=[], error=error_msg)
    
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

            prompt1 = """You are an SEO expert tasked with generating keyword variations from a seed keyword.
                Your goal is to generate relevant and semantically related keywords that align with the given intent.
                
                Seed Keyword: {Keyword}
                Target Intent: {Intent}
                Language: {Language}
                
                Please generate a list of keywords that:
                1. Are semantically related to the seed keyword
                2. Match the target intent
                3. Are relevant for SEO purposes
                4. Are formatted as: keyword, intent
                
                Example output:
                seed keyword benefits, 1
                best seed keyword options, 2
                seed keyword types, 1
                """.format(
                    Keyword=request.seed_keyword,
                    Intent=request.keyword_intent,
                    Language=request.language
                )
            
            prompt2 = """You are an SEO expert tasked with generating keyword variations from a seed keyword.
                Your goal is to generate relevant and semantically related keywords without considering intent.
                
                Seed Keyword: {Keyword}
                Language: {Language}
                
                Please generate a list of keywords that:
                1. Are semantically related to the seed keyword
                2. Are relevant for SEO purposes
                3. Are formatted as: keyword, intent
                
                Example output:
                seed keyword benefits, 1
                best seed keyword options, 2
                seed keyword types, 1
                """.format(
                    Keyword=request.seed_keyword,
                    Language=request.language
                )
            
            outputs = []
            for prompt in [prompt1, prompt2]:
                # Make API call using the general circuit breaker
                try:
                    completion = await self._ai_service.create_chat_completion(
                        messages=[{"role": "system", "content": prompt}],
                        temperature=1,  # Higher temperature for more variety
                        use_extraction_circuit=False  # Use general circuit for this task
                    )
                    outputs.append(completion.choices[0].message.content.split("\n"))
                except Exception as e:
                    if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                        logger.warning(f"Rate limit or quota error: {str(e)}")
                        raise Retry(defer=RETRY_DELAY)
                    raise
                
            # Extract the JSON string from the response
            try:
                keywords = [{"keyword": kw.split(",")[0].strip(), "intent": "".join([r.strip() for r in kw.split(",")[1:]])} for kw in outputs[0] if "," in kw]
                return KeywordGenerationResponse(keywords=keywords)
            except (IndexError, ValueError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordGenerationResponse(
                    keywords=[],
                    error=f"Failed to parse AI response: {str(e)}"
                )

        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)
            
            # Check for various timeout and network related errors that should be retried
            error_str = str(e).lower()
            if any(term in error_str for term in [
                "rate", "timeout", "timed out", "connection", "network", 
                "server", "unavailable", "overloaded", "busy", "retry", 
                "limit", "quota", "capacity"
            ]):
                logger.warning(f"Retryable error detected: {error_str}")
                # Use exponential backoff for network issues
                raise Retry(defer=RETRY_DELAY * 2)
                
            # For other errors, just return the error in the response
            return KeywordGenerationResponse(keywords=[], error=error_msg)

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
            
            prompt = """You are an SEO expert tasked with determining the intent behind keywords.
                Your goal is to classify each keyword's intent as:
                1 = Informational
                2 = Commercial
                3 = Transactional
                
                Language: {Language}
                
                Please analyze these keywords and return ONLY the intent numbers, one per line:
                {Keywords}
                
                Example output:
                1
                2
                3
                """.format(
                    Language=request.language,
                    Keywords="\n".join(request.keywords)
                )
            
            # Make API call using circuit breaker
            try:
                response = await self._ai_service.create_chat_completion(
                    messages=[{"role": "system", "content": prompt}],
                    temperature=0.3  # Lower temperature for consistent results
                )

            except Exception as e:
                error_msg = f"OpenAI API error: {str(e)}"
                logger.error(error_msg)
                if "rate" in str(e).lower() or "timeout" in str(e).lower():
                    raise Retry(defer=RETRY_DELAY)
                return KeywordIntentResponse(intents=[], error=error_msg)
            try:
                intents = [intent.replace(",", "").replace(" ", "") for intent in response.choices[0].message.content.split("\n")]
                return KeywordIntentResponse(intents=intents)
            except (IndexError, ValueError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordIntentResponse(
                    intents=[],
                    error=f"Failed to parse AI response: {str(e)}"
                )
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
        try:
            # Get embedding for focus keyword
            try:
                response = await self._ai_service.create_embedding(
                    input_text=request.focus_keyword,
                    model=settings.OPENAI_EMBEDDING_MODEL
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
                batch = request.keywords[i:i + batch_size]
                try:
                    response = await self._ai_service.create_embedding(
                        input_text=batch,
                        model=settings.OPENAI_EMBEDDING_MODEL
                    )
                    batch_scores = [
                        np.dot(r.embedding, focus_keyword_embedding) / 
                        (np.linalg.norm(r.embedding) * np.linalg.norm(focus_keyword_embedding)) 
                        for r in response.data
                    ]
                    similarity_scores.extend(batch_scores)
                except Exception as batch_error:
                    error_str = str(batch_error).lower()
                    if any(term in error_str for term in ["timeout", "rate limit", "quota", "capacity"]):
                        logger.warning(f"Retryable error in batch embedding: {error_str}")
                        raise Retry(defer=RETRY_DELAY * 2)
                    raise
                    
            return KeywordEmbeddingResponse(
                similarity_scores=similarity_scores,
                error=None
            )
        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)
            
            # Check for various timeout and network related errors
            error_str = str(e).lower()
            if any(term in error_str for term in [
                "rate", "timeout", "timed out", "connection", "network", 
                "server", "unavailable", "overloaded", "busy", "retry", 
                "limit", "quota", "capacity"
            ]):
                logger.warning(f"Retryable error detected in embeddings: {error_str}")
                raise Retry(defer=RETRY_DELAY * 2)
                
            return KeywordEmbeddingResponse(
                similarity_scores=[],
                error=error_msg
            )

# Core extraction functions
async def extract_keywords_from_content(content: str, focus_keyword: str, language: str, worker_ctx: Dict[str, Any] = None) -> List[str]:
    """
    Extract keywords from content with optimized error handling.
    
    Args:
        content: Markdown content to extract keywords from
        focus_keyword: Focus keyword to use for extraction
        language: Language of the content
        worker_ctx: Optional worker context for service sharing
        
    Returns:
        List[str]: Extracted keywords
    """
    # Initialize KeywordAIService with context
    keyword_service = KeywordAIService(worker_ctx=worker_ctx)
    
    # Check content size for potential timeout issues
    content_size = len(content)
    if content_size > 100000:  # 100KB of text is quite large
        # If not in production, then chop the content in half to prevent timeouts
        if not settings.ENVIRONMENT == "production":
            content = content[:content_size//5]
            logger.warning("Content was chopped to 20% of its original size due to non-production environment")
        else:
            logger.warning(f"Very large content detected: {content_size} characters. This may cause timeouts.")
    
    # If content is empty or too short, return basic keywords
    if not content or len(content.strip()) < 20:
        logger.warning(f"Content appears to be empty or too short for meaningful keyword extraction: {len(content)} chars")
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
            defer_value = getattr(retry_error, 'defer', None)
            if defer_value:
                logger.warning(f"Timeout or rate limit encountered during keyword extraction. Retrying with {defer_value}s delay.")
            else:
                logger.warning(f"Timeout or rate limit encountered during keyword extraction. Retrying (no defer value).")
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
            
        is_branded = False
        for branded_kw in settings.BRAND_NAMES:
            if branded_kw.lower() in kw.lower():
                is_branded = True
                break
        if not is_branded:
            filtered_keywords.append(kw)
    
    # Log how many keywords we filtered out
    branded_count = len(response.keywords) - len(filtered_keywords)
    if branded_count > 0:
        logger.info(f"Filtered out {branded_count} branded keywords")
    
    return filtered_keywords

# Storage and processing functions
async def store_keywords_in_database(keywords: List[str], brief_id: int, snapshot_id: int, source: str, language: str) -> int:
    """
    Store keywords in the database with optimized transaction patterns.
    
    Args:
        keywords: List of keywords to store
        brief_id: ID of the brief
        snapshot_id: ID of the snapshot
        source: Source of the keywords (tracked_page or competitor)
        language: Language of the keywords
        
    Returns:
        int: Number of keywords processed
    """
    # Update snapshot metadata with extraction timestamp
    async with optimized_transaction_pattern() as session:
        async with session.begin():
            # Update snapshot metadata with extraction timestamp
            refreshed_snapshot = None
            if source == 'competitor':
                refreshed_snapshot = await session.get(CompetitorSnapshot, snapshot_id)
            else:
                refreshed_snapshot = await session.get(PageSnapshot, snapshot_id)
            
            if refreshed_snapshot:
                refreshed_snapshot.page_metadata = {
                    **(refreshed_snapshot.page_metadata or {}),
                    "keyword_extraction_timestamp": datetime.now(UTC).isoformat()
                }
    
    # Use batch insert for better performance
    try:
        # Get snapshot for competitor keyword associations separately if needed
        snapshot = None
        if source == 'competitor':
            async with get_db_session() as snapshot_session:
                snapshot = await snapshot_session.get(CompetitorSnapshot, snapshot_id)
        
        # Use a fresh session specifically for batch insertion
        async with get_db_session() as keyword_session:
            try:
                # Use the batch insert function for better performance
                keyword_ids = await batch_insert_keywords(
                    db=keyword_session,
                    keywords=keywords,
                    brief_id=brief_id,
                    language=language
                )
                
                # If this is a competitor snapshot, create the competitor-keyword associations
                if source == 'competitor' and snapshot and keyword_ids:
                    # Create competitor snapshot keyword associations in bulk
                    now = datetime.now(UTC)
                    competitor_keyword_values = [
                        {
                            "competitor_snapshot_id": snapshot.id,
                            "keyword_id": keyword_id,
                            "created_at": now,
                            "updated_at": now,
                            "coverage_score": 0.0,
                            "is_deleted": False
                        }
                        for keyword_id in keyword_ids
                    ]
                    
                    if competitor_keyword_values:
                        # Use our new bulk insert utility for better conflict handling
                        await bulk_insert_with_conflict_handling(
                            session=keyword_session,
                            table=CompetitorSnapshotKeyword.__table__,
                            values=competitor_keyword_values,
                            unique_constraint='uq_competitor_snapshot_keyword'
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
                        stmt = (
                            pg_insert(Keyword)
                            .values(
                                keyword_text=keyword_text,
                                language=language,
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False
                            )
                            .on_conflict_do_nothing(
                                constraint='uq_keyword_text_language'
                            )
                            .returning(Keyword.id)
                        )
                        result = await keyword_session.execute(stmt)
                        keyword_id = result.scalar_one_or_none()
                        
                        # If keyword already exists, get its ID
                        if keyword_id is None:
                            stmt = select(Keyword.id).where(
                                Keyword.keyword_text == keyword_text,
                                Keyword.language == language
                            )
                            result = await keyword_session.execute(stmt)
                            keyword_id = result.scalar_one()
                            
                        # Create brief-keyword association
                        if keyword_id:
                            # Create brief-keyword link
                            stmt = (
                                pg_insert(BriefKeyword)
                                .values(
                                    brief_id=brief_id,
                                    keyword_id=keyword_id,
                                    source=source,
                                    is_primary=False,
                                    suggested=False,
                                    ai_suggested=True,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC),
                                    is_deleted=False
                                )
                                .on_conflict_do_nothing(
                                    constraint='uq_brief_keyword'
                                )
                            )
                            await keyword_session.execute(stmt)
                            
                            # Create competitor association if needed
                            if source == 'competitor' and snapshot:
                                stmt = (
                                    pg_insert(CompetitorSnapshotKeyword)
                                    .values(
                                        competitor_snapshot_id=snapshot.id,
                                        keyword_id=keyword_id,
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC),
                                        coverage_score=0.0,
                                        is_deleted=False
                                    )
                                    .on_conflict_do_nothing(
                                        constraint='uq_competitor_snapshot_keyword'
                                    )
                                )
                                await keyword_session.execute(stmt)
                                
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
async def process_keyword_extraction_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword extraction for a brief using graph-based approach with progress tracking.
    
    This is the main entry point for the graph-based orchestrator.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of the keyword extraction process
    """
    logger.info(f"Processing keyword extraction for brief {brief_id}")
    
    # Initialize task status tracking
    task_key = f"task:brief_{brief_id}:keyword_extraction"
    
    # Initialize task status
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name="keyword_extraction"
    )
    
    try:
        # Step 1: Get the brief and check for primary keyword
        brief = None
        focus_keyword = None
        
        async with optimized_transaction_pattern() as session:
            # Step 1a: Query data with a short transaction
            async with session.begin():
                # Get brief data
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                if not brief.focus_keyword:
                    raise ValueError(f"No focus keyword found for brief {brief_id}")
                
                # Check for primary keyword
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
                result = await session.execute(stmt)
                focus_keyword = result.scalar_one_or_none()
                # Commit happens automatically when block ends
        
        # Update progress to 10%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_extraction"
        )
        
        # Handle focus keyword if needed in a separate transaction
        if not focus_keyword and brief:
            async with optimized_transaction_pattern() as session:
                logger.info("Focus keyword not added to the keyword tables, adding")
                # Step 1b: Query existing keyword
                db_keyword = None
                async with session.begin():
                    stmt = select(Keyword).where(
                        Keyword.keyword_text == brief.focus_keyword,
                        Keyword.language == brief.language.value.lower(),
                    )
                    result = await session.execute(stmt)
                    db_keyword = result.scalar_one_or_none()
                
                # Step 1c: Create keyword if needed
                if not db_keyword:
                    async with session.begin():
                        db_keyword = Keyword(
                            keyword_text=brief.focus_keyword,
                            language=brief.language.value.lower(),
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        session.add(db_keyword)
                        await session.commit()  # Explicitly commit
                
                # Step 1d: Check existing brief keyword
                async with session.begin():
                    stmt = select(BriefKeyword).where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == db_keyword.id,
                    )
                    result = await session.execute(stmt)
                    focus_keyword = result.scalar_one_or_none()
                
                # Step 1e: Update or create brief keyword
                async with session.begin():
                    if focus_keyword:
                        focus_keyword.is_primary = True
                        session.add(focus_keyword)
                    else:
                        focus_keyword = BriefKeyword(
                            brief_id=brief_id,
                            keyword_id=db_keyword.id,
                            is_primary=True,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        session.add(focus_keyword)
                    # Commit happens automatically when block ends
        
        # Update progress to 20%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_extraction"
        )
        
        # Step 2: Get tracked pages and competitors in a separate transaction
        tracked_pages = []
        competitors = []
        
        async with optimized_transaction_pattern() as session:
            # Get tracked pages
            tracked_pages = await get_tracked_pages(brief_id)
            
            # Get competitors
            async with session.begin():
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
            
            logger.info(f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages to extract keywords from for brief {brief_id}")
        
        # Update progress to 30%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=30,
            task_name="keyword_extraction"
        )
        
        # Step 3: Submit extraction jobs
        # Create optimized job submission function with batching and concurrency control
        async def submit_jobs_in_batches(items, job_type, batch_size=5, source='tracked_page'):
            """Submit jobs in batches with optimized concurrency"""
            all_jobs = []
            
            # Define semaphore for concurrency control
            semaphore = asyncio.Semaphore(10)  # Allow up to 10 concurrent job submissions
            
            # Process items in batches
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                batch_jobs = []
                
                # Define job submission with retry
                async def submit_job_with_retry(item):
                    async with semaphore:  # Limit concurrent submissions
                        retry_count = 0
                        max_retries = 3
                        job = None
                        
                        # Use a new session for each job submission
                        async with optimized_transaction_pattern() as job_session:
                            while retry_count < max_retries and job is None:
                                try:
                                    # Get appropriate snapshot
                                    snapshot = None
                                    async with job_session.begin():
                                        if job_type == 'tracked_page':
                                            result = await job_session.execute(
                                                select(PageSnapshot)
                                                .where(PageSnapshot.tracked_page_id == item.id)
                                                .order_by(PageSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                        else:  # competitor
                                            # Check blacklist
                                            if any(domain_name in item.url for domain_name in settings.DOMAIN_BLACKLIST):
                                                logger.info(f"Competitor page {item.url} is blacklisted, skipping")
                                                return None
                                                
                                            result = await job_session.execute(
                                                select(CompetitorSnapshot)
                                                .where(CompetitorSnapshot.competitor_page_id == item.id)
                                                .order_by(CompetitorSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                    
                                    if not snapshot:
                                        logger.warning(f"No snapshot found for {job_type} {item.id}, skipping")
                                        return None
                                    
                                    # Generate deterministic job ID
                                    job_id = get_deterministic_job_id(
                                        "extract_keywords_from_snapshot_", 
                                        snapshot.id, 
                                        f"brief_{brief_id}"
                                    )
                                    
                                    # Enqueue job
                                    job = await redis.enqueue_job(
                                        'extract_keywords_from_snapshot',
                                        snapshot.id,
                                        brief_id,
                                        source=source if job_type == 'tracked_page' else 'competitor',
                                        _queue_name=queue_name,
                                        _job_id=job_id
                                    )
                                    
                                    if job is None:
                                        # Check if job is already running
                                        job_status = await get_job_status_safely(job_id, redis)
                                        logger.info(f"Job already queued for {job_type} {item.id} with status: {job_status}")
                                        # Return a reference object to track this job
                                        return {"job_id": job_id, "item_id": item.id, "status": job_status}
                                    
                                    logger.info(f"Successfully queued extraction job for {job_type} {item.id}")
                                    return job
                                    
                                except Exception as e:
                                    retry_count += 1
                                    wait_time = min(2 ** retry_count, 30)  # Exponential backoff
                                    logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(e)}")
                                    await asyncio.sleep(wait_time)
                            
                            if job is None:
                                logger.error(f"Failed to enqueue job for {job_type} {item.id} after {max_retries} attempts")
                                return None
                
                # Submit jobs for batch concurrently
                tasks = [submit_job_with_retry(item) for item in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Filter out None results and exceptions
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"Exception in job submission: {str(result)}")
                    elif result is not None:
                        batch_jobs.append(result)
                
                all_jobs.extend(batch_jobs)
                # Small delay between batches to avoid rate limits
                await asyncio.sleep(0.5)
            
            return all_jobs
            
        # Submit jobs in parallel for different sources
        submit_tasks = []
        
        # Queue tracked page extraction
        if tracked_pages:
            submit_tasks.append(submit_jobs_in_batches(
                tracked_pages, 'tracked_page', batch_size=5, source='tracked_page'
            ))
        
        # Queue competitor extraction
        if competitors:
            submit_tasks.append(submit_jobs_in_batches(
                competitors, 'competitor', batch_size=5, source='competitor'
            ))
            
        # Queue SEMrush related keywords
        semrush_job_id = get_deterministic_job_id("related_keywords_semrush", brief_id)
        semrush_job = await redis.enqueue_job(
            "get_related_keywords_semrush",
            brief_id,
            _queue_name=queue_name,
            _job_id=semrush_job_id
        )
        
        # Update progress to 40%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=40,
            task_name="keyword_extraction"
        )
        
        # Wait for all job submissions with timeout
        try:
            submission_results = await asyncio.wait_for(
                asyncio.gather(*submit_tasks, return_exceptions=True),
                timeout=300  # 5 minutes maximum for job submissions
            )
            
            # Flatten job lists and filter out None values
            extraction_jobs = []
            for result in submission_results:
                if isinstance(result, list):
                    extraction_jobs.extend([job for job in result if job is not None])
                elif isinstance(result, Exception):
                    logger.error(f"Exception in batch submission: {str(result)}")
            
            if semrush_job:
                extraction_jobs.append(semrush_job)
                logger.info(f"Queued job for getting related keywords from semrush: {brief_id}")
            else:
                logger.info("SEMrush job was already queued or running")
            
            logger.info(f"Successfully queued {len(extraction_jobs)} extraction jobs")
        except asyncio.TimeoutError:
            logger.error(f"Timed out submitting extraction jobs")
            extraction_jobs = []
        
        # Update progress to 50%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=50,
            task_name="keyword_extraction",
            metadata={"job_count": len(extraction_jobs)}
        )
        
        # Step 4: Process job results efficiently with batching
        # Only process actual ARQ jobs (not pseudo-job references)
        actual_jobs = [job for job in extraction_jobs if not isinstance(job, dict)]
        
        # Use utility for batch job processing with proper timeouts
        
        try:
            batch_results = await get_batch_job_results(
                jobs=actual_jobs,
                batch_size=10,
                timeout_per_batch=300,  # 5 minutes per batch
                default_value={"status": "timeout", "message": "Job timed out"}
            )
            
            # Process results
            completed = 0
            failed = 0
            
            for result in batch_results:
                if isinstance(result, Exception) or (isinstance(result, dict) and result.get("status") == "timeout"):
                    logger.error(f"Job failed with error: {str(result)}")
                    failed += 1
                else:
                    completed += 1
                    logger.info(f"Job completed: {result}")
            
            # Log completion status
            if failed > 0:
                logger.warning(f"Completed {completed} jobs with {failed} failures")
            else:
                logger.info(f"Successfully completed all {completed} extraction jobs")
            
        except Exception as e:
            logger.error(f"Error waiting for extraction jobs: {str(e)}")
            # Continue despite errors - we can still process what we have
        
        # Update progress to 70%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=70,
            task_name="keyword_extraction"
        )
        
        # Step 5: Calculate competitor usage and gap
        gap_job_id = get_deterministic_job_id("gap_calculation", brief_id)
        gap_job = await redis.enqueue_job(
            "calculate_competitor_usage_and_gap",
            brief_id,
            _queue_name=queue_name,
            _job_id=gap_job_id
        )
        
        # Wait for gap calculation to complete (required for scoring)
        if gap_job:
            try:
                gap_result = await wait_for_job_with_timeout(
                    gap_job, 
                    timeout=180,  # 3 minutes
                    default_value={"status": "timeout", "message": "Gap calculation timed out"}
                )
                logger.info("Competitor usage and gap calculation completed")
            except Exception as e:
                logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")
        
        # Update progress to 80%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=80,
            task_name="keyword_extraction"
        )
        
        # Step 6: Score keywords
        score_job_id = get_deterministic_job_id("score_keywords", brief_id)
        score_job = await redis.enqueue_job(
            "score_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=score_job_id
        )
        
        if score_job:
            try:
                score_result = await wait_for_job_with_timeout(
                    score_job, 
                    timeout=180,  # 3 minutes
                    default_value={"status": "timeout", "message": "Keyword scoring timed out"}
                )
                logger.info("Keyword scoring completed")
            except Exception as e:
                logger.error(f"Failed to score keywords: {str(e)}")
        else:
            logger.info("Keyword scoring job was already queued or running")
        
        # Update progress to 90%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=90,
            task_name="keyword_extraction"
        )
        
        # Step 7: Update brief metadata
        try:
            async with optimized_transaction_pattern() as session:
                # Get latest brief data
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found for final metadata update")
                    else:
                        # Prepare metadata
                        existing_metadata = brief.brief_metadata or {}
                        if isinstance(existing_metadata, str):
                            try:
                                existing_metadata = json.loads(existing_metadata)
                            except json.JSONDecodeError:
                                existing_metadata = {}
                        
                        # Update metadata
                        metadata = {
                            **existing_metadata,
                            "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_extraction_status": "completed",
                            "keyword_extraction_stats": {
                                "jobs_submitted": len(extraction_jobs),
                                "jobs_completed": completed,
                                "jobs_failed": failed
                            }
                        }
                        
                        # Update brief
                        brief.brief_metadata = metadata
        except Exception as e:
            logger.error(f"Error updating brief metadata: {str(e)}")
        
        # Update progress to 100%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="keyword_extraction"
        )
        
        return {
            "status": "completed",
            "brief_id": brief_id,
            "jobs_submitted": len(extraction_jobs),
            "message": "Keyword extraction completed successfully"
        }
        
    except Exception as e:
        error_msg = f"Error in keyword extraction for brief {brief_id}: {str(e)}"
        logger.error(error_msg)
        
        # Update status to error
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            error=str(e)
        )
        
        return {
            "status": "error",
            "error": str(e),
            "brief_id": brief_id
        }

async def process_keyword_placement_for_graph(redis: Union[Dict[str, Any], Redis], brief_id: int, force: bool = True) -> Dict[str, Any]:
    """
    Process keyword placement analysis with graph integration.
    
    This function analyzes where keywords could be placed in content.
    
    Args:
        redis: Either ARQ worker context dict or Redis client directly
        brief_id: ID of the brief to process
        force: If True, will recalculate placements even if they already exist
        
    Returns:
        Dict[str, Any]: Results of keyword placement processing
    """
    logger.info(f"Processing keyword placement for brief {brief_id}")
    
    # Get Redis client from context or use directly
    redis_client = redis.get('redis') if isinstance(redis, dict) else redis
    if redis_client is None:
        error_msg = f"Redis client is None [brief_id={brief_id}]"
        logger.error(error_msg)
        return {"status": "error", "message": error_msg, "brief_id": brief_id}
    
    # Initialize task status
    task_key = f"task:brief_{brief_id}:keyword_placement"
    
    try:
        # Initialize task status
        await update_task_status(
            redis=redis_client,
            task_key=task_key,
            status="running",
            progress=0,
            task_name="keyword_placement"
        )
        
        # Check prerequisite task completion (keyword_extraction)
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        extraction_status = await get_task_status_safely(redis_client, extraction_key, {})
        
        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {brief_id}, status: {extraction_status}"
            logger.warning(error_msg)
            
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="dependency_not_met",
                error="Keyword extraction must be completed first",
                metadata={"context_id": brief_id}
            )
            
            return {
                "status": "dependency_not_met", 
                "message": "Keyword extraction must be completed first",
                "brief_id": brief_id
            }
        
        # Import analyze_and_create_keyword_placements_core dynamically to avoid circular imports
        from src.app.core.worker.tasks.insights_tasks import analyze_and_create_keyword_placements_core
        
        # Update progress to 20%
        await update_task_status(
            redis=redis_client,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_placement"
        )
        
        # Check if we should skip based on existing data and force flag
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        raise ValueError(f"Brief {brief_id} not found")
                    
                    # Check brief metadata for existing keyword placement data
                    if brief.brief_metadata and isinstance(brief.brief_metadata, dict):
                        if brief.brief_metadata.get("keyword_placement_completed_at"):
                            logger.info(f"Keyword placement already completed for brief {brief_id}, skipping (force=False)")
                            
                            # Update task status
                            await update_task_status(
                                redis=redis_client,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="keyword_placement",
                                result="Already completed, skipping"
                            )
                            
                            return {
                                "status": "skipped",
                                "message": "Keyword placement already completed, skipping",
                                "brief_id": brief_id
                            }
        
        # Execute the keyword placement analysis
        try:
            # Execute with timeout
            task_timeout = 600  # 10 minutes
            result = await asyncio.wait_for(
                analyze_and_create_keyword_placements_core(redis_client, brief_id, force),
                timeout=task_timeout
            )
            
            # Update brief metadata
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        # Update metadata about keyword placement
                        existing_metadata = brief.brief_metadata or {}
                        if isinstance(existing_metadata, str):
                            try:
                                existing_metadata = json.loads(existing_metadata)
                            except json.JSONDecodeError:
                                existing_metadata = {}
                                
                        # Update the metadata
                        metadata = {
                            **existing_metadata,
                            "keyword_placement_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_placement_status": "completed"
                        }
                        brief.brief_metadata = metadata
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_placement"
            )
            
            return {
                "status": "completed",
                "message": "Keyword placement analysis completed successfully",
                "brief_id": brief_id,
                "result": result
            }
            
        except asyncio.TimeoutError:
            error_msg = f"Timeout when processing keyword placement for brief {brief_id}"
            logger.error(error_msg)
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="timeout",
                error=error_msg
            )
            
            return {
                "status": "timeout",
                "message": error_msg,
                "brief_id": brief_id
            }
            
        except Exception as e:
            error_msg = f"Error processing keyword placement for brief {brief_id}: {str(e)}"
            logger.error(error_msg)
            
            # Add stack trace for better debugging
            import traceback
            logger.error(f"Stack trace: {traceback.format_exc()}")
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
            
            return {
                "status": "error",
                "message": str(e),
                "brief_id": brief_id
            }
            
    except Exception as e:
        error_msg = f"Error in keyword placement analysis: {str(e)}"
        logger.error(error_msg)
        
        # Add stack trace for better debugging
        import traceback
        logger.error(f"Stack trace: {traceback.format_exc()}")
        
        # Update task status
        try:
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
        except Exception as redis_error:
            logger.error(f"Error updating task status: {str(redis_error)}")
        
        return {
            "status": "error",
            "message": str(e),
            "brief_id": brief_id
        }

# Worker-compatible entry points
async def extract_keywords_from_snapshot(ctx: Worker, snapshot_id: int, brief_id: int, source: str = 'tracked_page'):
    """
    Extract keywords from a snapshot with optimized progress tracking.
    
    Args:
        ctx: Worker context
        snapshot_id: ID of the snapshot
        brief_id: ID of the brief
        source: Source of the keywords ('tracked_page' or 'competitor')
        
    Returns:
        str: Result message
    """
    log = logger.bind(snapshot_id=snapshot_id, brief_id=brief_id, source=source)
    log.info("Starting keyword extraction")
    
    # Create Redis client and task key for status tracking
    redis = ctx.get('redis')
    task_key = f"task:snapshot_{snapshot_id}:keyword_extraction"
    
    # Process with proper progress tracking
    try:
        # Initialize task status if Redis is available
        if redis:
            # Check if task already completed
            is_valid = await is_valid_key_type(redis, task_key, "hash")
            if is_valid:
                task_data = await safe_hgetall(redis, task_key, {})
                if task_data.get("status") == "completed":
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
                metadata={"brief_id": str(brief_id), "source": source}
            )
        
        # Process the snapshot with optimized transaction patterns
        async with optimized_transaction_pattern() as session:
            # Get the snapshot and brief data
            brief = None
            snapshot = None
            has_existing_keywords = False
            
            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get the snapshot based on source
                if source == 'competitor':
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"CompetitorSnapshot with id {snapshot_id} not found")
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)
                    if not snapshot:
                        raise ValueError(f"PageSnapshot with id {snapshot_id} not found")
                
                # Check if keywords have already been extracted
                if (snapshot.page_metadata and snapshot.page_metadata.get("keyword_extraction_timestamp")):
                    # Check for existing keyword associations
                    if source == 'competitor':
                        stmt = select(CompetitorSnapshotKeyword).where(
                            CompetitorSnapshotKeyword.competitor_snapshot_id == snapshot_id
                        ).limit(1)
                    else:
                        stmt = select(BriefKeyword).where(
                            BriefKeyword.brief_id == brief_id,
                            BriefKeyword.source == source
                        ).limit(1)

                    result = await session.execute(stmt)
                    has_existing_keywords = result.scalar_one_or_none() is not None
                
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief with id {brief_id} not found")
            
            # Update progress
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="keyword_extraction"
                )
                
            # Early return if already processed
            if has_existing_keywords:
                log.info(f"Keywords already extracted for snapshot {snapshot_id}")
                
                # Update Redis status to completed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result="Keywords already extracted"
                    )
                    
                return f"Keywords already extracted for snapshot {snapshot_id}"
            
            # Check for markdown content
            if not snapshot.markdown_content:
                log.warning(f"No markdown content found for snapshot {snapshot_id}")
                
                # Update Redis status to failed
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        progress=0,
                        task_name="keyword_extraction",
                        error="No markdown content found"
                    )
                    
                return "No markdown content found"
            
            # Update progress
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=40,
                    task_name="keyword_extraction"
                )
                
            # Step 2: Extract keywords outside of transaction
            # Extract keywords with AI
            try:
                keywords = await extract_keywords_from_content(
                    content=snapshot.markdown_content,
                    focus_keyword=brief.focus_keyword,
                    language=brief.language.value,
                    worker_ctx=ctx
                )
                
                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="running",
                        progress=70,
                        task_name="keyword_extraction"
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
                        error=f"Error extracting keywords: {str(e)}"
                    )
                    
                # Check if it's a retry exception
                if hasattr(e, 'defer') or 'Retry' in str(type(e)):
                    log.info(f"Retrying keyword extraction for snapshot {snapshot_id}")
                    raise
                    
                return f"Error extracting keywords: {str(e)}"
                
            # Step 3: Store keywords in database
            try:
                processed_keywords = await store_keywords_in_database(
                    keywords=keywords,
                    brief_id=brief_id,
                    snapshot_id=snapshot_id,
                    source=source,
                    language=brief.language.value.lower()
                )
                
                # Update progress
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="keyword_extraction",
                        result=f"Successfully extracted {processed_keywords} keywords"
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
                        error=f"Error storing keywords: {str(e)}"
                    )
                    
                return f"Error storing keywords: {str(e)}"
                
    except Retry as retry_error:
        # This is a special case for retryable errors - pass through to let ARQ handle it
        log.warning(f"Retryable error for snapshot {snapshot_id}")
        
        # Update Redis status if available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="retry",
                progress=30,
                error="Rate limit or timeout, retrying"
            )
        
        raise  # Re-raise Retry exception to let ARQ handle it properly
        
    except Exception as e:
        log.error(f"Unexpected error in keyword extraction: {str(e)}")
        
        # Update Redis status if available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
        
        # Wrap in more informative exception
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def calculate_competitor_usage_and_gap(ctx: Worker, brief_id: int):
    """
    Calculate keyword usage across competitors and identify content gaps.
    
    This function analyzes how keywords are used across competitors and identifies
    gaps where competitors are using keywords that the tracked page is not.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        
    Returns:
        str: Result message
    """
    logger.info(f"Calculating competitor usage and gap for brief {brief_id}")
    
    try:
        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            keywords = []
            competitors = []
            tracked_snapshot = None
            
            async with session.begin():
                # Get keywords
                stmt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                keywords = result.all()
                
                # Get competitor IDs
                stmt = (
                    select(CompetitorPage.id)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitor_ids = result.scalars().all()
                
                # Get competitor snapshots
                stmt = (
                    select(CompetitorSnapshot)
                    .where(CompetitorSnapshot.competitor_page_id.in_(competitor_ids))
                    .distinct(CompetitorSnapshot.competitor_page_id)
                    .order_by(CompetitorSnapshot.competitor_page_id, CompetitorSnapshot.scraped_at.desc())
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
                
                # Get tracked page snapshot - FIXED: Get only the most recent snapshot
                stmt = (
                    select(PageSnapshot)
                    .join(TrackedPage, PageSnapshot.tracked_page_id == TrackedPage.id)
                    .where(TrackedPage.brief_id == brief_id)
                    .order_by(PageSnapshot.scraped_at.desc())
                    .limit(1)
                )
                result = await session.execute(stmt)
                tracked_snapshot = result.scalar_one_or_none()
                # Commit happens here, releasing locks
            
            # Step 2: Validate data outside of transaction
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
                
            if not competitors:
                logger.info(f"No competitors found for brief {brief_id}")
                raise ValueError(f"No competitors found for brief {brief_id}")
                
            if not tracked_snapshot:
                logger.info(f"No tracked page snapshot found for brief {brief_id}")
                raise ValueError(f"No tracked page snapshot found for brief {brief_id}")
            
            # Step 3: Process data without holding locks
            # Pre-compile regex patterns for better performance
            regex_patterns = {
                keyword_text: re.compile(rf'\b{re.escape(keyword_text)}\b', re.IGNORECASE)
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
                batch = keywords[i:i + batch_size]
                batch_updates = []
                
                for brief_keyword, keyword_text in batch:
                    try:
                        # Count occurrences in competitor content using pre-compiled pattern
                        pattern = regex_patterns[keyword_text]
                        values = []
                        for competitor in competitors:
                            count = len(pattern.findall(competitor.markdown_content)) if competitor.markdown_content else 0
                            values.append(count)
                        
                        # Count occurrences in tracked page content
                        domestic_count = len(pattern.findall(tracked_snapshot.markdown_content)) if tracked_snapshot.markdown_content else 0
                        
                        # Add to batch updates
                        batch_updates.append({
                            "brief_keyword_id": brief_keyword.id,
                            "competitor_usage": {
                                "competitor_usage": values,
                                "domestic_usage": domestic_count
                            }
                        })
                        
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
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "competitor_usage_completed_at": datetime.now(UTC).isoformat(),
                            "competitor_usage_status": "completed",
                            "competitor_usage_stats": {
                                "total_keywords": total_keywords,
                                "processed_keywords": processed_keywords,
                                "successful_updates": len(updates)
                            }
                        }
            except SQLAlchemyError as e:
                logger.error(f"Error updating brief metadata: {str(e)}")
                # Don't raise here as the main task was completed
            
            logger.info(f"Completed processing {processed_keywords}/{total_keywords} keywords with {len(updates)} successful updates")
            return "✅ Successfully calculated competitor usage and gap"
            
    except Exception as e:
        logger.exception(f"Error calculating competitor usage and gap for brief {brief_id}: {e}")
        # Determine if we should retry based on the error type
        if isinstance(e, (SQLAlchemyError, ConnectionError)) or "deadlock" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        raise

async def score_keywords(ctx: Worker, brief_id: int):
    """
    Score keywords based on various factors including intent, volume, and gap analysis.
    
    This function assigns a score to each keyword based on:
    1. Intent match with the primary keyword
    2. Search volume (from SEMrush data)
    3. Content gap (keyword is used by competitors but not in our content)
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        
    Returns:
        str: Result message
    """
    logger.info(f"Scoring keywords for brief {brief_id}")
    
    try:
        async with optimized_transaction_pattern() as session:
            # Get brief data
            async with session.begin():
                # Get brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                    
                # Get primary keyword intent
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id, 
                    BriefKeyword.is_primary.is_(True)
                )
                result = await session.execute(stmt)
                primary_keyword = result.scalar_one_or_none()
                
                if not primary_keyword:
                    logger.warning(f"No primary keyword found for brief {brief_id}")
                    primary_intent = None
                else:
                    primary_intent = primary_keyword.intent
                    
                # Get all keywords
                stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id)
                result = await session.execute(stmt)
                keywords = result.scalars().all()
                
                if not keywords:
                    logger.error(f"No keywords found for brief {brief_id}")
                    raise ValueError(f"No keywords found for brief {brief_id}")
            
            # Process in batches to reduce transaction time
            batch_size = 100
            total_keywords = len(keywords)
            processed = 0
            
            for i in range(0, total_keywords, batch_size):
                batch = keywords[i:i + batch_size]
                
                # Process keywords outside of transaction
                scored_keywords = []
                for keyword in batch:
                    # Calculate intent score
                    intent_score = 0
                    if primary_intent and keyword.intent:
                        intent_score = 1 if any(intent in keyword.intent for intent in primary_intent) else 0
                    
                    # Calculate volume score (normalized)
                    volume_score = 0
                    if keyword.volume:
                        # Use log scale to normalize volume
                        volume_score = np.log10(keyword.volume + 1) / 6
                    
                    # Calculate gap score
                    gap_score = 0
                    if keyword.competitor_usage and "competitor_usage" in keyword.competitor_usage and "domestic_usage" in keyword.competitor_usage:
                        # Gap exists if any competitor uses keyword but tracked page doesn't
                        gap = any(keyword.competitor_usage["competitor_usage"]) and keyword.competitor_usage["domestic_usage"] == 0
                        gap_score = 1 if gap else 0
                    
                    # Calculate final score using weights from settings
                    score = np.dot(
                        [intent_score, volume_score, gap_score],
                        settings.KEYWORD_SCORING_WEIGHTS
                    )
                    
                    scored_keywords.append((keyword.id, score))
                    processed += 1
                
                # Update scores in database
                async with session.begin():
                    for keyword_id, score in scored_keywords:
                        keyword = await session.get(BriefKeyword, keyword_id)
                        if keyword:
                            keyword.score = score
                
                # Log progress
                if i + batch_size < total_keywords:
                    logger.info(f"Processed {processed}/{total_keywords} keywords")
            
            # Mark top 100 keywords as suggested
            async with session.begin():
                stmt = (
                    select(BriefKeyword)
                    .where(BriefKeyword.brief_id == brief_id)
                    .order_by(BriefKeyword.score.desc())
                    .limit(100)
                )
                result = await session.execute(stmt)
                top_keywords = result.scalars().all()
                
                for keyword in top_keywords:
                    keyword.suggested = True
                    keyword.ai_suggested = True
            
            # Update brief metadata
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "keyword_scoring_completed_at": datetime.now(UTC).isoformat(),
                        "keyword_scoring_stats": {
                            "total_keywords": total_keywords,
                            "processed": processed,
                            "suggested": len(top_keywords)
                        }
                    }
            
            logger.info(f"Successfully scored {processed} keywords for brief {brief_id}")
            return f"✅ Successfully scored {processed} keywords for brief {brief_id}"
            
    except Exception as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        
        # Check if it's a retryable error
        if isinstance(e, (SQLAlchemyError, ConnectionError)) or "deadlock" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
            
        raise Exception(f"Failed to score keywords: {str(e)}")

async def get_google_autocomplete_suggestions(ctx: Worker, brief_id: int):
    """
    Get keyword suggestions from Google Autocomplete.
    
    This function fetches autocomplete suggestions based on the focus keyword
    and adds them to the brief's keywords.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        
    Returns:
        List[int]: List of created keyword IDs
    """
    logger.info(f"Getting autocomplete suggestions for brief {brief_id}")
    
    try:
        async with optimized_transaction_pattern() as session:
            # Step 1: Get the brief
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief with id {brief_id} not found")
                
                # Get SERP service
                service = ctx.get('serp_service')
                if not service:
                    raise ValueError("SERP service not available in worker context")
            
            # Step 2: Make API call outside transaction
            request = SerpApiKeywordRequest(
                query=brief.focus_keyword,
                gl=brief.country.value,
                hl=brief.language.value,
                google_domain="google.com",
            )
            
            response = await service.get_autocomplete_suggestions(request)
            if response.error:
                logger.error(f"Error getting autocomplete suggestions: {response.error}")
                raise Exception(f"SERP API error: {response.error}")
            
            # Step 3: Store keywords in database
            keyword_ids = []
            for keyword_data in response.keywords:
                keyword_text = keyword_data.strip().lower()
                
                # Skip if it's a branded keyword
                if any(brand.lower() in keyword_text for brand in settings.BRAND_NAMES):
                    continue
                
                try:
                    # Insert keyword with on conflict do nothing
                    async with session.begin():
                        stmt = (
                            pg_insert(Keyword)
                            .values(
                                keyword_text=keyword_text,
                                language=brief.language.value.lower(),
                                created_at=datetime.now(UTC),
                                updated_at=datetime.now(UTC),
                                is_deleted=False
                            )
                            .on_conflict_do_nothing(
                                constraint='uq_keyword_text_language'
                            )
                            .returning(Keyword.id)
                        )
                        result = await session.execute(stmt)
                        keyword_id = result.scalar_one_or_none()
                        
                        # If keyword already exists, get its ID
                        if keyword_id is None:
                            stmt = select(Keyword.id).where(
                                Keyword.keyword_text == keyword_text,
                                Keyword.language == brief.language.value.lower()
                            )
                            result = await session.execute(stmt)
                            keyword_id = result.scalar_one()
                        
                        # Create brief-keyword association
                        if keyword_id:
                            stmt = (
                                pg_insert(BriefKeyword)
                                .values(
                                    brief_id=brief_id,
                                    keyword_id=keyword_id,
                                    source="google_autocomplete",
                                    is_primary=False,
                                    suggested=False,
                                    ai_suggested=True,
                                    created_at=datetime.now(UTC),
                                    updated_at=datetime.now(UTC),
                                    is_deleted=False
                                )
                                .on_conflict_do_nothing(
                                    constraint='uq_brief_keyword'
                                )
                            )
                            await session.execute(stmt)
                            keyword_ids.append(keyword_id)
                except Exception as e:
                    logger.error(f"Error creating keyword '{keyword_text}': {str(e)}")
            
            # Step 4: Update brief metadata
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "google_autocomplete_completed_at": datetime.now(UTC).isoformat(),
                        "google_autocomplete_stats": {
                            "keywords_processed": len(response.keywords),
                            "keywords_stored": len(keyword_ids)
                        }
                    }
            
            logger.info(f"Successfully processed {len(keyword_ids)} autocomplete suggestions for brief {brief_id}")
            return keyword_ids
            
    except Exception as e:
        logger.error(f"Error getting autocomplete suggestions for brief {brief_id}: {str(e)}")
        
        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        
        raise

async def get_related_keywords_semrush(ctx: Worker, brief_id: int):
    """
    Get related keywords from SEMrush with circuit breaker and optimized DB access.
    
    This function fetches related keywords based on the focus keyword 
    and adds them to the brief's keywords.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Information about the process result
    """
    logger.info(f"Getting related keywords from SEMrush for brief {brief_id}")
    
    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get('semrush_service')
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}
        
        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Get brief information with a short transaction
            brief = None
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Log information about the brief
                logger.info(f"Processing SEMrush related keywords for brief {brief_id} with focus keyword '{brief.focus_keyword}'")
            
            # Create SEMrush request outside of transaction
            if not brief.focus_keyword:
                logger.warning(f"No focus keyword found for brief {brief_id}")
                return {"status": "warning", "message": "No focus keyword found"}
                
            request = SemrushKeywordRequest(
                keyword=brief.focus_keyword,
                country=brief.country.value,
                database=brief.country.value.lower(),
                keyword_count=settings.SEMRUSH_RELATED_KEYWORD_COUNT
            )
            
            # Make SEMrush API call with circuit breaker
            response = await semrush_service.get_related_keywords(request)
            if response.error:
                logger.error(f"SEMrush API error: {response.error}")
                return {"status": "error", "message": f"SEMrush API error: {response.error}"}
            
            # Process results and store keywords
            if not response.keywords:
                logger.warning("No related keywords found from SEMrush")
                return {"status": "warning", "message": "No related keywords found"}
            
            # Use batch insertion for better performance
            keyword_ids = []
            
            # Process in batches to avoid DB transaction timeouts
            batch_size = 50
            for i in range(0, len(response.keywords), batch_size):
                batch = response.keywords[i:i + batch_size]
                
                try:
                    # Use optimized DB session for batch processing
                    batch_ids = await batch_insert_keywords(
                        db=session,
                        keywords=batch,
                        brief_id=brief_id,
                        language=brief.language.value.lower()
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
                        batch = keyword_ids[i:i + batch_size]
                        await session.execute(
                            update(BriefKeyword)
                            .where(
                                BriefKeyword.brief_id == brief_id,
                                BriefKeyword.keyword_id.in_(batch)
                            )
                            .values(
                                source="semrush",
                                updated_at=datetime.now(UTC)
                            )
                        )
            
            # Update brief metadata in separate transaction
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "semrush_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_stats": {
                            "keywords_processed": len(response.keywords),
                            "keywords_stored": len(keyword_ids)
                        }
                    }
                    
            logger.info(f"Successfully processed {len(keyword_ids)} related keywords from SEMrush for brief {brief_id}")
            return {
                "status": "success",
                "keywords_processed": len(response.keywords),
                "keywords_stored": len(keyword_ids)
            }
                
    except Exception as e:
        error_msg = f"Error getting related keywords from SEMrush: {str(e)}"
        logger.error(error_msg)
        
        # Check if it's a retryable error
        if "rate limit" in str(e).lower() or "timeout" in str(e).lower():
            raise Retry(defer=RETRY_DELAY)
        
        return {"status": "error", "message": error_msg}

async def get_keyword_data_from_semrush(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    """
    Get keyword data from SEMrush API for difficulty and volume.
    
    This function enriches keywords with SEMrush data including:
    - Search volume
    - Keyword difficulty
    - CPC
    - Competition
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)
        
    Returns:
        Dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword data from SEMrush for brief {brief_id}")
    
    try:
        # Get SEMrush service with circuit breaker from context
        semrush_service = ctx.get('semrush_service')
        if not semrush_service:
            logger.error("SEMrush service not available in worker context")
            return {"status": "error", "message": "SEMrush service not available"}
            
        # Initialize Redis for task status tracking
        redis = ctx.get('redis')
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
        
        # Use optimized transaction pattern to reduce lock time
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            brief = None
            keywords_to_process = []
            
            async with session.begin():
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.brief_id == brief_id)
                )
                
                # Filter by keyword_ids if provided
                if keyword_ids:
                    query = query.where(BriefKeyword.keyword_id.in_(keyword_ids))
                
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
                    metadata={"keyword_count": len(keywords_to_process)}
                )
            
            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for brief {brief_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="semrush_data",
                        result="No keywords found"
                    )
                return {"status": "warning", "message": "No keywords found"}
            
            # Process keywords in batches
            batch_size = settings.SEMRUSH_DATA_BATCH_SIZE
            total_keywords = len(keywords_to_process)
            processed = 0
            successful = 0
            
            # Prepare keyword texts for API
            batches = []
            current_batch = []
            batch_mapping = {}  # Maps keyword text to brief_keyword for each batch
            
            for i, (brief_keyword, keyword_text) in enumerate(keywords_to_process):
                current_batch.append(keyword_text)
                if keyword_text not in batch_mapping:
                    batch_mapping[keyword_text] = []
                batch_mapping[keyword_text].append(brief_keyword)
                
                # When batch is full or this is the last item, add to batches
                if len(current_batch) >= batch_size or i == total_keywords - 1:
                    batches.append({
                        "keywords": current_batch.copy(),
                        "mapping": batch_mapping.copy()
                    })
                    current_batch = []
                    batch_mapping = {}
            
            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="semrush_data",
                    metadata={"batch_count": len(batches)}
                )
            
            # Process each batch with SEMrush API
            for batch_index, batch in enumerate(batches):
                try:
                    # Create request for this batch
                    request = SemrushKeywordDataRequest(
                        keywords=batch["keywords"],
                        database=brief.country.value.lower(),
                        display_limit=len(batch["keywords"])
                    )
                    
                    # Make API call with circuit breaker
                    logger.info(f"Calling SEMrush API for batch {batch_index+1}/{len(batches)} ({len(batch['keywords'])} keywords)")
                    response = await semrush_service.get_keyword_data(request)
                    
                    if response.error:
                        logger.error(f"SEMrush API error for batch {batch_index+1}: {response.error}")
                        continue
                    
                    if not response.keywords:
                        logger.warning(f"No data returned from SEMrush for batch {batch_index+1}")
                        continue
                    
                    # Update keywords with SEMrush data in a new transaction
                    async with session.begin():
                        for keyword_data in response.keywords:
                            keyword_text = keyword_data.get("keyword")
                            if not keyword_text:
                                continue
                                
                            # Get all brief_keywords that match this keyword text
                            brief_keywords = batch["mapping"].get(keyword_text, [])
                            if not brief_keywords:
                                continue
                                
                            # Update each matching brief_keyword
                            for brief_keyword in brief_keywords:
                                # Parse numeric values with error handling
                                volume = keyword_data.get("volume", "0")
                                if volume == "0-10":
                                    volume = 5  # Use average for range
                                else:
                                    try:
                                        volume = int(volume.replace(",", ""))
                                    except (ValueError, AttributeError):
                                        volume = 0
                                
                                kd = keyword_data.get("kd", "0")
                                try:
                                    kd = float(kd.replace("%", ""))
                                except (ValueError, AttributeError):
                                    kd = 0
                                    
                                # Update the brief_keyword
                                brief_keyword.volume = volume
                                brief_keyword.kd = kd
                                brief_keyword.cpc = keyword_data.get("cpc", 0)
                                brief_keyword.competition = keyword_data.get("competition", 0)
                                brief_keyword.updated_at = datetime.now(UTC)
                                session.add(brief_keyword)
                                successful += 1
                    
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
                            metadata={
                                "processed": processed,
                                "total": total_keywords,
                                "successful": successful
                            }
                        )
                    
                    # Add delay between batches to avoid rate limits
                    if batch_index < len(batches) - 1:
                        await asyncio.sleep(1)
                        
                except Exception as batch_error:
                    logger.error(f"Error processing batch {batch_index+1}: {str(batch_error)}")
                    # Continue with next batch instead of failing entire process
            
            # Update brief metadata with completion status
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "semrush_data_completed_at": datetime.now(UTC).isoformat(),
                        "semrush_data_stats": {
                            "total_keywords": total_keywords,
                            "processed": processed,
                            "successful": successful
                        }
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
                        "successful": successful
                    }
                )
            
            logger.info(f"Completed SEMrush data enrichment for brief {brief_id}: {successful}/{total_keywords} keywords updated")
            return {
                "status": "success",
                "keywords_processed": processed,
                "keywords_updated": successful
            }
            
    except Retry:
        # For Retry exceptions, update status and re-raise
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="retry",
                error="Rate limit or timeout, retrying"
            )
        raise
        
    except Exception as e:
        error_msg = f"Error getting keyword data from SEMrush: {str(e)}"
        logger.error(error_msg)
        
        # Update status to error if Redis is available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=error_msg
            )
        
        # Check if it's a retryable error
        if any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"]):
            raise Retry(defer=RETRY_DELAY)
        
        return {"status": "error", "message": error_msg}

async def generate_keywords_from_seed(ctx: Worker, brief_id: int, seed_keyword_id: int):
    """
    Generate keywords from a seed keyword using AI.
    
    This function uses the OpenAI API to generate semantically related keywords
    based on a seed keyword, and adds them to the brief.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        seed_keyword_id: ID of the seed keyword
        
    Returns:
        Dict[str, Any]: Results of the generation process
    """
    logger.info(f"Generating keywords from seed keyword {seed_keyword_id} for brief {brief_id}")
    
    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)
        
        # Initialize task status tracking
        redis = ctx.get('redis')
        task_key = f"task:brief_{brief_id}:seed_keywords"
        
        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="seed_keywords"
            )
        
        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Get the seed keyword and brief data
            brief = None
            seed_keyword = None
            seed_keyword_text = None
            seed_keyword_intent = None
            
            async with session.begin():
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Get the seed keyword
                stmt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.id == seed_keyword_id
                    )
                )
                result = await session.execute(stmt)
                row = result.one_or_none()
                
                if not row:
                    raise ValueError(f"Seed keyword {seed_keyword_id} not found for brief {brief_id}")
                
                seed_keyword, seed_keyword_text = row
                seed_keyword_intent = seed_keyword.intent
                
                logger.info(f"Generating keywords from seed: '{seed_keyword_text}' with intent: {seed_keyword_intent}")
            
            # Update progress to 20%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=20,
                    task_name="seed_keywords"
                )
            
            # Step 2: Generate keywords using AI
            request = KeywordGenerationRequest(
                seed_keyword=seed_keyword_text,
                keyword_intent=seed_keyword_intent or "",
                language=brief.language.value
            )
            
            response = await ai_service.generate_keywords_from_seed(request)
            if response.error:
                logger.error(f"Error generating keywords: {response.error}")
                
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        error=response.error
                    )
                    
                return {"status": "error", "message": response.error}
            
            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=50,
                    task_name="seed_keywords",
                    metadata={"keyword_count": len(response.keywords)}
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
                        result="No keywords generated"
                    )
                    
                return {"status": "warning", "message": "No keywords generated"}
            
            # Step 3: Store generated keywords in database
            keywords_to_store = [item["keyword"] for item in response.keywords]
            intents_map = {item["keyword"]: item["intent"] for item in response.keywords}
            
            # Use batch insertion
            keyword_ids = await batch_insert_keywords(
                db=session,
                keywords=keywords_to_store,
                brief_id=brief_id,
                language=brief.language.value.lower()
            )
            
            # Update progress to 80%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=80,
                    task_name="seed_keywords",
                    metadata={"stored_count": len(keyword_ids)}
                )
            
            # Step 4: Update intents and metadata for each keyword
            if keyword_ids:
                # Get the keywords we just inserted to update their intents
                async with session.begin():
                    stmt = (
                        select(BriefKeyword, Keyword.keyword_text)
                        .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                        .where(
                            BriefKeyword.brief_id == brief_id,
                            BriefKeyword.keyword_id.in_(keyword_ids)
                        )
                    )
                    result = await session.execute(stmt)
                    keyword_rows = result.all()
                    
                    # Update each keyword's intent and metadata
                    for brief_keyword, keyword_text in keyword_rows:
                        if keyword_text in intents_map:
                            brief_keyword.intent = intents_map[keyword_text]
                            brief_keyword.source = "ai_generated"
                            brief_keyword.ai_suggested = True
                            brief_keyword.updated_at = datetime.now(UTC)
                            session.add(brief_keyword)
            
            # Step 5: Update brief metadata
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "seed_generation_completed_at": datetime.now(UTC).isoformat(),
                        "seed_generation_stats": {
                            "seed_keyword": seed_keyword_text,
                            "keywords_generated": len(response.keywords),
                            "keywords_stored": len(keyword_ids)
                        }
                    }
            
            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="seed_keywords",
                    result=f"Generated {len(keyword_ids)} keywords"
                )
            
            logger.info(f"Successfully generated {len(keyword_ids)} keywords from seed keyword '{seed_keyword_text}'")
            return {
                "status": "success",
                "seed_keyword": seed_keyword_text,
                "keywords_generated": len(response.keywords),
                "keywords_stored": len(keyword_ids)
            }
        
    except Exception as e:
        error_msg = f"Error generating keywords from seed: {str(e)}"
        logger.error(error_msg)
        
        # Update task status
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=error_msg
            )
        
        # Check if it's a retryable error
        if (hasattr(e, 'defer') or 
            'Retry' in str(type(e)) or 
            any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"])):
            raise Retry(defer=RETRY_DELAY)
        
        return {"status": "error", "message": error_msg}

async def get_keyword_intents(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    """
    Get keyword intents for a list of keywords using AI.
    
    This function analyzes keywords and classifies their intent:
    1 = Informational
    2 = Commercial
    3 = Transactional
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)
        
    Returns:
        Dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword intents for brief {brief_id}")
    
    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)
        
        # Initialize Redis for task status tracking
        redis = ctx.get('redis')
        task_key = f"task:brief_{brief_id}:intents"
        
        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="intents"
            )
        
        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            brief = None
            keywords_to_process = []
            
            async with session.begin():
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.intent.is_(None)  # Only process keywords without intent
                    )
                )
                
                # Filter by keyword_ids if provided
                if keyword_ids:
                    query = query.where(BriefKeyword.keyword_id.in_(keyword_ids))
                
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
                    metadata={"keyword_count": len(keywords_to_process)}
                )
            
            # Early return if no keywords to process
            if not keywords_to_process:
                logger.info(f"No keywords need intent classification for brief {brief_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="intents",
                        result="No keywords need classification"
                    )
                return {"status": "success", "message": "No keywords need classification"}
            
            # Step 2: Process keywords in batches
            batch_size = 100  # Process up to 100 keywords at once
            total_keywords = len(keywords_to_process)
            processed = 0
            updated = 0
            
            # Process in batches to avoid overwhelming the API
            for i in range(0, total_keywords, batch_size):
                batch = keywords_to_process[i:i + batch_size]
                
                # Extract keyword texts and create mapping
                keyword_texts = [kw_text for _, kw_text in batch]
                keyword_map = {kw_text: brief_kw for brief_kw, kw_text in batch}
                
                # Create intent request
                request = KeywordIntentRequest(
                    keywords=keyword_texts,
                    language=brief.language.value
                )
                
                # Get intents from AI service
                try:
                    logger.info(f"Getting intents for batch of {len(keyword_texts)} keywords")
                    response = await ai_service.get_keyword_intents(request)
                    
                    if response.error:
                        logger.error(f"Error getting intents: {response.error}")
                        continue
                    
                    # Process results
                    if len(response.intents) != len(keyword_texts):
                        logger.warning(f"Intent response length mismatch: got {len(response.intents)}, expected {len(keyword_texts)}")
                        # Try to process as many as we can
                    
                    # Update keywords with intents
                    async with session.begin():
                        for idx, intent in enumerate(response.intents):
                            if idx >= len(keyword_texts):
                                break
                                
                            keyword_text = keyword_texts[idx]
                            brief_keyword = keyword_map.get(keyword_text)
                            
                            if brief_keyword and intent:
                                # Clean intent value
                                intent_value = intent.strip()
                                if intent_value not in ["1", "2", "3"]:
                                    # Default to informational if invalid
                                    intent_value = "1"
                                
                                brief_keyword.intent = intent_value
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
                                "total": total_keywords
                            }
                        )
                    
                    # Add a small delay between batches to avoid rate limits
                    if i + batch_size < total_keywords:
                        await asyncio.sleep(1)
                        
                except Exception as batch_error:
                    logger.error(f"Error processing intent batch: {str(batch_error)}")
                    # Continue with next batch instead of failing entire process
            
            # Update brief metadata with completion information
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "intent_classification_completed_at": datetime.now(UTC).isoformat(),
                        "intent_classification_stats": {
                            "keywords_processed": processed,
                            "keywords_updated": updated
                        }
                    }
            
            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="intents",
                    metadata={
                        "processed": processed,
                        "updated": updated
                    }
                )
            
            logger.info(f"Completed intent classification for brief {brief_id}: {updated}/{processed} keywords updated")
            return {
                "status": "success",
                "keywords_processed": processed,
                "keywords_updated": updated
            }
            
    except Exception as e:
        error_msg = f"Error classifying keyword intents: {str(e)}"
        logger.error(error_msg)
        
        # Update status to error if Redis is available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=error_msg
            )
        
        # Check if it's a retryable error
        if (hasattr(e, 'defer') or 
            'Retry' in str(type(e)) or 
            any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"])):
            raise Retry(defer=RETRY_DELAY)
        
        return {"status": "error", "message": error_msg}

async def get_keyword_embeddings(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    """
    Get keyword embeddings and calculate cosine similarity to focus keyword.
    
    This function:
    1. Gets embeddings for all keywords
    2. Gets embedding for focus keyword
    3. Calculates cosine similarity between each keyword and the focus keyword
    4. Updates the database with similarity scores
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        keyword_ids: Optional list of keyword IDs to process (if None, all brief keywords)
        
    Returns:
        Dict[str, Any]: Result information
    """
    logger.info(f"Getting keyword embeddings for brief {brief_id}")
    
    try:
        # Get AI service from context
        ai_service = KeywordAIService(worker_ctx=ctx)
        
        # Initialize Redis for task status tracking
        redis = ctx.get('redis')
        task_key = f"task:brief_{brief_id}:embeddings"
        
        # Initialize task status
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=0,
                task_name="embeddings"
            )
        
        # Use optimized transaction pattern
        async with optimized_transaction_pattern() as session:
            # Step 1: Query data with a short transaction
            brief = None
            focus_keyword = None
            keywords_to_process = []
            
            async with session.begin():
                # Get the brief
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Get focus keyword
                focus_keyword = brief.focus_keyword
                if not focus_keyword:
                    raise ValueError(f"No focus keyword found for brief {brief_id}")
                
                # Get keywords to process
                query = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.brief_id == brief_id)
                )
                
                # Filter by keyword_ids if provided
                if keyword_ids:
                    query = query.where(BriefKeyword.keyword_id.in_(keyword_ids))
                
                result = await session.execute(query)
                keywords_to_process = result.all()
                
                logger.info(f"Found {len(keywords_to_process)} keywords to process for embeddings with focus keyword '{focus_keyword}'")
            
            # Update progress to 10%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=10,
                    task_name="embeddings",
                    metadata={"keyword_count": len(keywords_to_process)}
                )
            
            # Early return if no keywords to process
            if not keywords_to_process:
                logger.warning(f"No keywords found for brief {brief_id}")
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="completed",
                        progress=100,
                        task_name="embeddings",
                        result="No keywords found"
                    )
                return {"status": "warning", "message": "No keywords found"}
            
            # Step 2: Process embeddings
            # Extract keyword texts and create mapping
            keyword_texts = [kw_text for _, kw_text in keywords_to_process]
            keyword_map = {kw_text: brief_kw for brief_kw, kw_text in keywords_to_process}
            
            # Create embedding request
            request = KeywordEmbeddingRequest(
                keywords=keyword_texts,
                focus_keyword=focus_keyword
            )
            
            # Get embeddings and similarity scores
            logger.info(f"Getting embeddings for {len(keyword_texts)} keywords")
            response = await ai_service.get_keyword_embeddings(request)
            
            if response.error:
                error_msg = f"Error getting embeddings: {response.error}"
                logger.error(error_msg)
                if redis:
                    await update_task_status(
                        redis=redis,
                        task_key=task_key,
                        status="failed",
                        error=error_msg
                    )
                return {"status": "error", "message": error_msg}
            
            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=50,
                    task_name="embeddings"
                )
            
            # Step 3: Update keywords with similarity scores
            updated = 0
            
            # Process in smaller batches to avoid long transactions
            batch_size = 50
            similarity_scores = response.similarity_scores
            
            for i in range(0, len(keyword_texts), batch_size):
                batch_texts = keyword_texts[i:i + batch_size]
                batch_scores = similarity_scores[i:i + batch_size] if i < len(similarity_scores) else []
                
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
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = {
                        **(brief.brief_metadata or {}),
                        "embeddings_completed_at": datetime.now(UTC).isoformat(),
                        "embeddings_stats": {
                            "keywords_processed": len(keyword_texts),
                            "keywords_updated": updated
                        }
                    }
            
            # Update progress to 100%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="embeddings",
                    metadata={
                        "processed": len(keyword_texts),
                        "updated": updated
                    }
                )
            
            logger.info(f"Completed embeddings for brief {brief_id}: {updated}/{len(keyword_texts)} keywords updated")
            return {
                "status": "success",
                "keywords_processed": len(keyword_texts),
                "keywords_updated": updated
            }
            
    except Exception as e:
        error_msg = f"Error processing keyword embeddings: {str(e)}"
        logger.error(error_msg)
        
        # Update status to error if Redis is available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=error_msg
            )
        
        # Check if it's a retryable error
        if (hasattr(e, 'defer') or 
            'Retry' in str(type(e)) or 
            any(term in str(e).lower() for term in ["rate", "timeout", "limit", "capacity"])):
            raise Retry(defer=RETRY_DELAY)
        
        return {"status": "error", "message": error_msg}

# Main entry point used by legacy code
async def extract_keywords(ctx: Worker, brief_id: int):
    """
    Legacy entry point that now redirects to the graph-based implementation.
    
    This function has been replaced by process_keyword_extraction_for_graph and should not be
    used directly in new code. It's maintained for backward compatibility.
    
    Args:
        ctx: Worker context
        brief_id: Brief ID
        
    Returns:
        Dict: Result of keyword extraction
    """
    logger.info(f"Legacy extract_keywords function called for brief {brief_id}, delegating to graph-based implementation")
    
    # Delegate to the graph-based implementation
    redis = ctx['redis']
    return await process_keyword_extraction_for_graph(redis, brief_id)

# Modify the graph execution function to include all the new tasks
async def process_keyword_extraction_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword extraction for a brief using graph-based approach with progress tracking.
    
    This is the main entry point for the graph-based orchestrator.
    
    Args:
        redis: Redis client
        brief_id: ID of the brief
        
    Returns:
        Dict[str, Any]: Results of the keyword extraction process
    """
    logger.info(f"Processing keyword extraction for brief {brief_id}")
    
    # Initialize task status tracking
    task_key = f"task:brief_{brief_id}:keyword_extraction"
    
    # Initialize task status
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name="keyword_extraction"
    )
    
    try:
        # Step 1: Get the brief and check for primary keyword
        brief = None
        focus_keyword = None
        
        async with optimized_transaction_pattern() as session:
            # Step 1a: Query data with a short transaction
            async with session.begin():
                # Get brief data
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                if not brief.focus_keyword:
                    raise ValueError(f"No focus keyword found for brief {brief_id}")
                
                # Check for primary keyword
                stmt = select(BriefKeyword).where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
                result = await session.execute(stmt)
                focus_keyword = result.scalar_one_or_none()
                # Commit happens automatically when block ends
        
        # Update progress to 10%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_extraction"
        )
        
        # Handle focus keyword if needed in a separate transaction
        if not focus_keyword and brief:
            async with optimized_transaction_pattern() as session:
                logger.info("Focus keyword not added to the keyword tables, adding")
                # Step 1b: Query existing keyword
                db_keyword = None
                async with session.begin():
                    stmt = select(Keyword).where(
                        Keyword.keyword_text == brief.focus_keyword,
                        Keyword.language == brief.language.value.lower(),
                    )
                    result = await session.execute(stmt)
                    db_keyword = result.scalar_one_or_none()
                
                # Step 1c: Create keyword if needed
                if not db_keyword:
                    async with session.begin():
                        db_keyword = Keyword(
                            keyword_text=brief.focus_keyword,
                            language=brief.language.value.lower(),
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        session.add(db_keyword)
                        await session.commit()  # Explicitly commit
                
                # Step 1d: Check existing brief keyword
                async with session.begin():
                    stmt = select(BriefKeyword).where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == db_keyword.id,
                    )
                    result = await session.execute(stmt)
                    focus_keyword = result.scalar_one_or_none()
                
                # Step 1e: Update or create brief keyword
                async with session.begin():
                    if focus_keyword:
                        focus_keyword.is_primary = True
                        session.add(focus_keyword)
                    else:
                        focus_keyword = BriefKeyword(
                            brief_id=brief_id,
                            keyword_id=db_keyword.id,
                            is_primary=True,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC),
                            is_deleted=False
                        )
                        session.add(focus_keyword)
                    # Commit happens automatically when block ends
        
        # Update progress to 20%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_extraction"
        )
        
        # Step 2: Get tracked pages and competitors in a separate transaction
        tracked_pages = []
        competitors = []
        
        async with optimized_transaction_pattern() as session:
            # Get tracked pages
            tracked_pages = await get_tracked_pages(brief_id)
            
            # Get competitors
            async with session.begin():
                stmt = (
                    select(CompetitorPage)
                    .join(BriefCompetitor)
                    .where(BriefCompetitor.brief_id == brief_id)
                )
                result = await session.execute(stmt)
                competitors = result.scalars().all()
            
            logger.info(f"Found {len(competitors)} competitors and {len(tracked_pages)} tracked pages to extract keywords from for brief {brief_id}")
        
        # Update progress to 30%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=30,
            task_name="keyword_extraction"
        )
        
        # Step 3: Submit extraction jobs
        # Create optimized job submission function with batching and concurrency control
        async def submit_jobs_in_batches(items, job_type, batch_size=5, source='tracked_page'):
            """Submit jobs in batches with optimized concurrency"""
            all_jobs = []
            
            # Define semaphore for concurrency control
            semaphore = asyncio.Semaphore(10)  # Allow up to 10 concurrent job submissions
            
            # Process items in batches
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                batch_jobs = []
                
                # Define job submission with retry
                async def submit_job_with_retry(item):
                    async with semaphore:  # Limit concurrent submissions
                        retry_count = 0
                        max_retries = 3
                        job = None
                        
                        # Use a new session for each job submission
                        async with optimized_transaction_pattern() as job_session:
                            while retry_count < max_retries and job is None:
                                try:
                                    # Get appropriate snapshot
                                    snapshot = None
                                    async with job_session.begin():
                                        if job_type == 'tracked_page':
                                            result = await job_session.execute(
                                                select(PageSnapshot)
                                                .where(PageSnapshot.tracked_page_id == item.id)
                                                .order_by(PageSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                        else:  # competitor
                                            # Check blacklist
                                            if any(domain_name in item.url for domain_name in settings.DOMAIN_BLACKLIST):
                                                logger.info(f"Competitor page {item.url} is blacklisted, skipping")
                                                return None
                                                
                                            result = await job_session.execute(
                                                select(CompetitorSnapshot)
                                                .where(CompetitorSnapshot.competitor_page_id == item.id)
                                                .order_by(CompetitorSnapshot.scraped_at.desc())
                                                .limit(1)
                                            )
                                            snapshot = result.scalar_one_or_none()
                                    
                                    if not snapshot:
                                        logger.warning(f"No snapshot found for {job_type} {item.id}, skipping")
                                        return None
                                    
                                    # Generate deterministic job ID
                                    job_id = get_deterministic_job_id(
                                        "extract_keywords_from_snapshot_", 
                                        snapshot.id, 
                                        f"brief_{brief_id}"
                                    )
                                    
                                    # Enqueue job
                                    job = await redis.enqueue_job(
                                        'extract_keywords_from_snapshot',
                                        snapshot.id,
                                        brief_id,
                                        source=source if job_type == 'tracked_page' else 'competitor',
                                        _queue_name=queue_name,
                                        _job_id=job_id
                                    )
                                    
                                    if job is None:
                                        # Check if job is already running
                                        job_status = await get_job_status_safely(job_id, redis)
                                        logger.info(f"Job already queued for {job_type} {item.id} with status: {job_status}")
                                        # Return a reference object to track this job
                                        return {"job_id": job_id, "item_id": item.id, "status": job_status}
                                    
                                    logger.info(f"Successfully queued extraction job for {job_type} {item.id}")
                                    return job
                                    
                                except Exception as e:
                                    retry_count += 1
                                    wait_time = min(2 ** retry_count, 30)  # Exponential backoff
                                    logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(e)}")
                                    await asyncio.sleep(wait_time)
                            
                            if job is None:
                                logger.error(f"Failed to enqueue job for {job_type} {item.id} after {max_retries} attempts")
                                return None
                
                # Submit jobs for batch concurrently
                tasks = [submit_job_with_retry(item) for item in batch]
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Filter out None results and exceptions
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"Exception in job submission: {str(result)}")
                    elif result is not None:
                        batch_jobs.append(result)
                
                all_jobs.extend(batch_jobs)
                # Small delay between batches to avoid rate limits
                await asyncio.sleep(0.5)
            
            return all_jobs
            
        # Submit jobs in parallel for different sources
        submit_tasks = []
        
        # Queue tracked page extraction
        if tracked_pages:
            submit_tasks.append(submit_jobs_in_batches(
                tracked_pages, 'tracked_page', batch_size=5, source='tracked_page'
            ))
        
        # Queue competitor extraction
        if competitors:
            submit_tasks.append(submit_jobs_in_batches(
                competitors, 'competitor', batch_size=5, source='competitor'
            ))
            
        # Queue SEMrush related keywords
        semrush_job_id = get_deterministic_job_id("related_keywords_semrush", brief_id)
        semrush_job = await redis.enqueue_job(
            "get_related_keywords_semrush",
            brief_id,
            _queue_name=queue_name,
            _job_id=semrush_job_id
        )
        
        # Update progress to 40%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=40,
            task_name="keyword_extraction"
        )
        
        # Wait for all job submissions with timeout
        try:
            submission_results = await asyncio.wait_for(
                asyncio.gather(*submit_tasks, return_exceptions=True),
                timeout=300  # 5 minutes maximum for job submissions
            )
            
            # Flatten job lists and filter out None values
            extraction_jobs = []
            for result in submission_results:
                if isinstance(result, list):
                    extraction_jobs.extend([job for job in result if job is not None])
                elif isinstance(result, Exception):
                    logger.error(f"Exception in batch submission: {str(result)}")
            
            if semrush_job:
                extraction_jobs.append(semrush_job)
                logger.info(f"Queued job for getting related keywords from semrush: {brief_id}")
            else:
                logger.info("SEMrush job was already queued or running")
            
            logger.info(f"Successfully queued {len(extraction_jobs)} extraction jobs")
        except asyncio.TimeoutError:
            logger.error(f"Timed out submitting extraction jobs")
            extraction_jobs = []
        
        # Update progress to 50%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=50,
            task_name="keyword_extraction",
            metadata={"job_count": len(extraction_jobs)}
        )
        
        # Step 4: Process job results efficiently with batching
        # Only process actual ARQ jobs (not pseudo-job references)
        actual_jobs = [job for job in extraction_jobs if not isinstance(job, dict)]
        
        # Use utility for batch job processing with proper timeouts
        
        try:
            batch_results = await get_batch_job_results(
                jobs=actual_jobs,
                batch_size=10,
                timeout_per_batch=300,  # 5 minutes per batch
                default_value={"status": "timeout", "message": "Job timed out"}
            )
            
            # Process results
            completed = 0
            failed = 0
            
            for result in batch_results:
                if isinstance(result, Exception) or (isinstance(result, dict) and result.get("status") == "timeout"):
                    logger.error(f"Job failed with error: {str(result)}")
                    failed += 1
                else:
                    completed += 1
                    logger.info(f"Job completed: {result}")
            
            # Log completion status
            if failed > 0:
                logger.warning(f"Completed {completed} jobs with {failed} failures")
            else:
                logger.info(f"Successfully completed all {completed} extraction jobs")
            
        except Exception as e:
            logger.error(f"Error waiting for extraction jobs: {str(e)}")
            # Continue despite errors - we can still process what we have
        
        # Update progress to 70%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=70,
            task_name="keyword_extraction"
        )
        
        # Step 5: Calculate competitor usage and gap
        gap_job_id = get_deterministic_job_id("gap_calculation", brief_id)
        gap_job = await redis.enqueue_job(
            "calculate_competitor_usage_and_gap",
            brief_id,
            _queue_name=queue_name,
            _job_id=gap_job_id
        )
        
        # Wait for gap calculation to complete (required for scoring)
        if gap_job:
            try:
                gap_result = await wait_for_job_with_timeout(
                    gap_job, 
                    timeout=180,  # 3 minutes
                    default_value={"status": "timeout", "message": "Gap calculation timed out"}
                )
                logger.info("Competitor usage and gap calculation completed")
            except Exception as e:
                logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")
        
        # Update progress to 80%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=80,
            task_name="keyword_extraction"
        )
        
        # Step 6: Score keywords
        score_job_id = get_deterministic_job_id("score_keywords", brief_id)
        score_job = await redis.enqueue_job(
            "score_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=score_job_id
        )
        
        if score_job:
            try:
                score_result = await wait_for_job_with_timeout(
                    score_job, 
                    timeout=180,  # 3 minutes
                    default_value={"status": "timeout", "message": "Keyword scoring timed out"}
                )
                logger.info("Keyword scoring completed")
            except Exception as e:
                logger.error(f"Failed to score keywords: {str(e)}")
        else:
            logger.info("Keyword scoring job was already queued or running")
        
        # Update progress to 90%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=90,
            task_name="keyword_extraction"
        )
        
        # Step 7: Update brief metadata
        try:
            async with optimized_transaction_pattern() as session:
                # Get latest brief data
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found for final metadata update")
                    else:
                        # Prepare metadata
                        existing_metadata = brief.brief_metadata or {}
                        if isinstance(existing_metadata, str):
                            try:
                                existing_metadata = json.loads(existing_metadata)
                            except json.JSONDecodeError:
                                existing_metadata = {}
                        
                        # Update metadata
                        metadata = {
                            **existing_metadata,
                            "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_extraction_status": "completed",
                            "keyword_extraction_stats": {
                                "jobs_submitted": len(extraction_jobs),
                                "jobs_completed": completed,
                                "jobs_failed": failed
                            }
                        }
                        
                        # Update brief
                        brief.brief_metadata = metadata
        except Exception as e:
            logger.error(f"Error updating brief metadata: {str(e)}")
        
        # Update progress to 100%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="completed",
            progress=100,
            task_name="keyword_extraction"
        )
        
        return {
            "status": "completed",
            "brief_id": brief_id,
            "jobs_submitted": len(extraction_jobs),
            "message": "Keyword extraction completed successfully"
        }
        
    except Exception as e:
        error_msg = f"Error in keyword extraction for brief {brief_id}: {str(e)}"
        logger.error(error_msg)
        
        # Update status to error
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            error=str(e)
        )
        
        return {
            "status": "error",
            "error": str(e),
            "brief_id": brief_id
        }

async def process_keyword_placement_for_graph(redis: Union[Dict[str, Any], Redis], brief_id: int, force: bool = True) -> Dict[str, Any]:
    """
    Process keyword placement analysis with graph integration.
    
    This function analyzes where keywords could be placed in content.
    
    Args:
        redis: Either ARQ worker context dict or Redis client directly
        brief_id: ID of the brief to process
        force: If True, will recalculate placements even if they already exist
        
    Returns:
        Dict[str, Any]: Results of keyword placement processing
    """
    logger.info(f"Processing keyword placement for brief {brief_id}")
    
    # Get Redis client from context or use directly
    redis_client = redis.get('redis') if isinstance(redis, dict) else redis
    if redis_client is None:
        error_msg = f"Redis client is None [brief_id={brief_id}]"
        logger.error(error_msg)
        return {"status": "error", "message": error_msg, "brief_id": brief_id}
    
    # Initialize task status
    task_key = f"task:brief_{brief_id}:keyword_placement"
    
    try:
        # Initialize task status
        await update_task_status(
            redis=redis_client,
            task_key=task_key,
            status="running",
            progress=0,
            task_name="keyword_placement"
        )
        
        # Check prerequisite task completion (keyword_extraction)
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        extraction_status = await get_task_status_safely(redis_client, extraction_key, {})
        
        if not extraction_status or extraction_status.get("status") != "completed":
            error_msg = f"Keyword extraction not completed for brief {brief_id}, status: {extraction_status}"
            logger.warning(error_msg)
            
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="dependency_not_met",
                error="Keyword extraction must be completed first",
                metadata={"context_id": brief_id}
            )
            
            return {
                "status": "dependency_not_met", 
                "message": "Keyword extraction must be completed first",
                "brief_id": brief_id
            }
        
        # Import analyze_and_create_keyword_placements_core dynamically to avoid circular imports
        from src.app.core.worker.tasks.insights_tasks import analyze_and_create_keyword_placements_core
        
        # Update progress to 20%
        await update_task_status(
            redis=redis_client,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_placement"
        )
        
        # Check if we should skip based on existing data and force flag
        if not force:
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        raise ValueError(f"Brief {brief_id} not found")
                    
                    # Check brief metadata for existing keyword placement data
                    if brief.brief_metadata and isinstance(brief.brief_metadata, dict):
                        if brief.brief_metadata.get("keyword_placement_completed_at"):
                            logger.info(f"Keyword placement already completed for brief {brief_id}, skipping (force=False)")
                            
                            # Update task status
                            await update_task_status(
                                redis=redis_client,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="keyword_placement",
                                result="Already completed, skipping"
                            )
                            
                            return {
                                "status": "skipped",
                                "message": "Keyword placement already completed, skipping",
                                "brief_id": brief_id
                            }
        
        # Execute the keyword placement analysis
        try:
            # Execute with timeout
            task_timeout = 600  # 10 minutes
            result = await asyncio.wait_for(
                analyze_and_create_keyword_placements_core(redis_client, brief_id, force),
                timeout=task_timeout
            )
            
            # Update brief metadata
            async with optimized_transaction_pattern() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        # Update metadata about keyword placement
                        existing_metadata = brief.brief_metadata or {}
                        if isinstance(existing_metadata, str):
                            try:
                                existing_metadata = json.loads(existing_metadata)
                            except json.JSONDecodeError:
                                existing_metadata = {}
                                
                        # Update the metadata
                        metadata = {
                            **existing_metadata,
                            "keyword_placement_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_placement_status": "completed"
                        }
                        brief.brief_metadata = metadata
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_placement"
            )
            
            return {
                "status": "completed",
                "message": "Keyword placement analysis completed successfully",
                "brief_id": brief_id,
                "result": result
            }
            
        except asyncio.TimeoutError:
            error_msg = f"Timeout when processing keyword placement for brief {brief_id}"
            logger.error(error_msg)
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="timeout",
                error=error_msg
            )
            
            return {
                "status": "timeout",
                "message": error_msg,
                "brief_id": brief_id
            }
            
        except Exception as e:
            error_msg = f"Error processing keyword placement for brief {brief_id}: {str(e)}"
            logger.error(error_msg)
            
            # Add stack trace for better debugging
            import traceback
            logger.error(f"Stack trace: {traceback.format_exc()}")
            
            # Update task status
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
            
            return {
                "status": "error",
                "message": str(e),
                "brief_id": brief_id
            }
            
    except Exception as e:
        error_msg = f"Error in keyword placement analysis: {str(e)}"
        logger.error(error_msg)
        
        # Add stack trace for better debugging
        import traceback
        logger.error(f"Stack trace: {traceback.format_exc()}")
        
        # Update task status
        try:
            await update_task_status(
                redis=redis_client,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
        except Exception as redis_error:
            logger.error(f"Error updating task status: {str(redis_error)}")
        
        return {
            "status": "error",
            "message": str(e),
            "brief_id": brief_id
        }

# Main entry point used by legacy code
async def extract_keywords(ctx: Worker, brief_id: int):
    """
    Legacy entry point that now redirects to the graph-based implementation.
    
    This function has been replaced by process_keyword_extraction_for_graph and should not be
    used directly in new code. It's maintained for backward compatibility.
    
    Args:
        ctx: Worker context
        brief_id: Brief ID
        
    Returns:
        Dict: Result of keyword extraction
    """
    logger.info(f"Legacy extract_keywords function called for brief {brief_id}, delegating to graph-based implementation")
    
    # Delegate to the graph-based implementation
    redis = ctx['redis']
    return await process_keyword_extraction_for_graph(redis, brief_id) 