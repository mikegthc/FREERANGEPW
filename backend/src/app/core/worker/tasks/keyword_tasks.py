import asyncio
import re
from datetime import UTC, datetime
from typing import Any, List, Dict, Optional, Union
import numpy as np
from arq.worker import Retry, Worker
from loguru import logger
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from redis.asyncio import Redis
from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.core.utils.db_optimization import optimized_transaction_pattern, bulk_insert_with_conflict_handling
from src.app.core.utils.circuit_breaker import CircuitBreaker

from src.app.core.utils.redis_helpers import (
    update_task_status, safe_hmset, safe_hgetall, safe_hset, 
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
    KeywordExtractionResponse,
    KeywordEmbeddingResponse,
    KeywordIntentResponse,
    KeywordGenerationResponse,
)
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushService,
)
from src.app.services.serp_service import SerpApiKeywordRequest
from src.app.core.worker.utils import (
    get_tracked_pages, 
    get_deterministic_job_id, 
    batch_insert_keywords, 
    wait_for_job_with_timeout,
    get_job_status_safely,
    get_task_status_safely,
    diagnose_redis_key
)
from src.app.core.worker.constants import (
    MAX_RETRIES,
    RETRY_DELAY,
    HTTP_TIMEOUT,
    WAIT_TIMEOUT,
    queue_name,
    MAX_KEYWORDS
)
import json

class KeywordAIService:
    """Service for handling keyword-related AI operations directly in the keyword tasks module."""
    
    def __init__(self, worker_ctx=None):
        """Initialize the service.
        
        Args:
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.worker_ctx = worker_ctx
        self.mock = settings.MOCK_API
        self.api_key = settings.OPENAI_API_KEY
        
        # Get or create AI service from worker context
        self._ai_service = worker_ctx.get('ai_service') if worker_ctx else None
        if not self._ai_service:
            self._ai_service = AIService(api_key=self.api_key, mock=self.mock)
    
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
        """Extract keywords from content using OpenAI.
        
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
            
            # Make API call using the content extraction circuit breaker for better timeout handling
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
        """Generate keywords from a seed keyword.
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
                # Make API call using the official client
                try:
                    completion = await self._ai_service.create_chat_completion(
                        messages=[{"role": "system", "content": prompt}],
                        temperature=1  # Higher temperature for more variety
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
        """Get keyword intents using OpenAI.
        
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
            
            # Make API call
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
        """Get keyword embeddings using OpenAI.
        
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

async def _extract_keywords_with_ai(markdown_content: str, focus_keyword: str, language: str, worker_ctx: Dict[str, Any] = None) -> List[str]:
    """
    Extract keywords from content using AI service.
    
    Args:
        markdown_content: Content to extract keywords from
        focus_keyword: Focus keyword to use for extraction
        language: Language of the content
        worker_ctx: Optional worker context for service sharing
        
    Returns:
        List[str]: Extracted keywords
    """
    # Initialize KeywordAIService with context
    keyword_service = KeywordAIService(worker_ctx=worker_ctx)
    
    # Check content size for potential timeout issues
    content_size = len(markdown_content)
    if content_size > 1000:  # 100KB of text is quite large

        # if not in production, then chop the content in half
        if not settings.ENVIRONMENT == "production":
            markdown_content = markdown_content[:content_size//5]
            logger.warning("Content was chopped to 20% of its original size due to non-production environment")
        else:
            logger.warning(f"Very large content detected: {content_size} characters. This may cause timeouts.")
    
    # If content is empty or too short, return basic keywords
    if not markdown_content or len(markdown_content.strip()) < 20:
        logger.warning(f"Content appears to be empty or too short for meaningful keyword extraction: {len(markdown_content)} chars")
        # Generate basic keywords from focus keyword
        return [
            focus_keyword.lower(),
        ]
    
    # Extract keywords with full error handling and timeout
    request = KeywordExtractionRequest(
        content=markdown_content,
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

async def extract_keywords_with_ai(ctx: Worker, markdown_content: str, focus_keyword: str, language: str) -> List[str]:
    """
    Worker-compatible function to extract keywords from content.
    
    Args:
        ctx: Worker context
        markdown_content: Content to extract keywords from
        focus_keyword: Focus keyword to use for extraction
        language: Language of the content
        
    Returns:
        List[str]: Extracted keywords
    """
    return await _extract_keywords_with_ai(markdown_content, focus_keyword, language, worker_ctx=ctx)

async def generate_keywords_from_seed(ctx: Worker, brief_id: int, seed_keyword_id: int):
    """
    Generate keywords from a seed keyword.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        seed_keyword_id: ID of the seed keyword
        
    Returns:
        str: Result message
    """
    logger.info(f"Generating keywords from seed: {seed_keyword_id}")
    try:
        async with get_db_session() as session:
            # Get brief and keyword data
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief not found: {brief_id}")
            language = brief.language.value.lower()
            
            seed_keyword = await session.get(Keyword, seed_keyword_id)
            if not seed_keyword:
                raise ValueError(f"Seed keyword not found: {seed_keyword_id}")
            
            # Get intent
            result = await session.execute(
                select(BriefKeyword.intent)
                .where(
                    BriefKeyword.brief_id == brief_id,
                    BriefKeyword.is_primary.is_(True)
                )
            )
            intent = result.scalar_one_or_none()
            if not intent:
                intent = "1"
                logger.warning("Intent not found for focus keyword")
            
            # Initialize KeywordAIService
            keyword_service = KeywordAIService(worker_ctx=ctx)
            
            # Make the request
            response = await keyword_service.generate_keywords_from_seed(KeywordGenerationRequest(
                seed_keyword=seed_keyword.keyword_text,
                language=language,
                keyword_intent=intent
            ))
            
            # Handle errors
            if response.error:
                logger.error(f"Error generating keywords from seed: {response.error}")
                raise Retry(defer=RETRY_DELAY)
            
            # Process and store keywords
            for keyword_data in response.keywords:
                keyword_text = keyword_data["keyword"].strip().lower()
                
                # Create keyword
                stmt = (
                    pg_insert(Keyword)
                    .values(
                        keyword_text=keyword_text,
                        language=brief.language.value.lower(),
                        volume=None,
                        kd=None,
                        score=None,
                        competitor_usage=None,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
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
                    stmt = select(Keyword.id).where(Keyword.keyword_text == keyword_text)
                    result = await session.execute(stmt)
                    keyword_id = result.scalar_one()
                
                if not keyword_id:
                    logger.warning(f"Failed to create keyword: {keyword_text}")
                    continue
                    
                logger.debug(f"Created new keyword: {keyword_text}")
                
                # Create brief-keyword link
                stmt = (
                    pg_insert(BriefKeyword)
                    .values(
                        brief_id=brief_id,
                        keyword_id=keyword_id,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    .on_conflict_do_nothing(
                        constraint='uq_brief_keyword'
                    )
                )
                await session.execute(stmt)
                logger.debug(f"Created new brief-keyword link for: {keyword_text}")
            
            # Commit changes
            await session.commit()
            return f"Successfully generated {len(response.keywords)} keywords from seed: {seed_keyword_id}"
    except Exception as e:
        logger.error(f"Error generating keywords from seed: {str(e)}")
        raise

async def get_keyword_intents(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    """
    Get keyword intents for a list of keywords.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        keyword_ids: List of keyword IDs
        
    Returns:
        str: Result message
    """
    if not keyword_ids:
        logger.info(f"No keywords given for intention extraction, skipping")
        return f"Skipped intention extraction for brief {brief_id}"
        
    logger.debug(f"Getting keyword intents for brief {brief_id} and {len(keyword_ids)} keywords")
    try:
        async with get_db_session() as session:
            # Get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
                
            language = brief.language.value
            
            # Get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            
            # Initialize KeywordAIService
            keyword_service = KeywordAIService(worker_ctx=ctx)
            
            # Create request
            request = KeywordIntentRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                language=language
            )
            
            # Make API call
            response = await keyword_service.get_keyword_intents(request)
            if not response:
                logger.info(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword intent found for brief {brief_id} and keywords {keyword_ids}")
                
            if response.error:
                logger.error(f"Error getting keyword intent for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            
            # Store keyword data in db
            for keyword_id, intents in zip(keyword_ids, response.intents):
                stmt = (
                    select(BriefKeyword)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        BriefKeyword.keyword_id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                    
                db_keyword.intent = intents
                
            # Commit changes
            await session.commit()
            logger.info(f"Stored keyword intents for brief {brief_id}")
            return f"Stored keyword intents for brief {brief_id}"
            
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword intents for brief {brief_id}: {str(e)}")
        raise

async def get_keyword_embeddings(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    """
    Get keyword embeddings for a list of keywords.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief
        keyword_ids: List of keyword IDs
        
    Returns:
        str: Result message
    """
    logger.info(f"Getting keyword embeddings for brief {brief_id} and keywords {keyword_ids}")
    try:
        async with get_db_session() as session:
            # Get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
                
            focus_keyword = brief.focus_keyword
            
            # Get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            
            # Initialize KeywordAIService
            keyword_service = KeywordAIService(worker_ctx=ctx)
            
            # Create request
            request = KeywordEmbeddingRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                focus_keyword=focus_keyword
            )
            
            # Make API call
            response = await keyword_service.get_keyword_embeddings(request)
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise Exception(f"AI API error: {response.error}")
            
            # Store keyword data in db
            for keyword_id, similarity_score in zip(keyword_ids, response.similarity_scores):
                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.id == keyword_id,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_id} not found")
                    
                db_keyword.cosine_similarity = similarity_score
                
            # Commit changes
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
            
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise

async def _store_keywords_in_database(keywords: List[str], brief_id: int, snapshot_id: int, source: str, language: str) -> int:
    """
    Store keywords in the database.
    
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
    
    # Store keywords using batch insert in a separate session
    processed_keywords = 0
    try:
        # Try batch insertion first - this is the optimized path
        # Create a completely new session specifically for batch insertion
        # rather than reusing a potentially transaction-active session
        processed_keywords = 0
        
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
                        # Use yet another fresh session for competitor associations
                        async with get_db_session() as comp_session:
                            async with comp_session.begin():
                                competitor_keyword_stmt = pg_insert(CompetitorSnapshotKeyword).values(competitor_keyword_values)
                                competitor_keyword_stmt = competitor_keyword_stmt.on_conflict_do_nothing(
                                    constraint='uq_competitor_snapshot_keyword'
                                )
                                await comp_session.execute(competitor_keyword_stmt)
                
                logger.info(f"Successfully inserted {len(keyword_ids)} keywords from {source} snapshot {snapshot_id}")
                processed_keywords = len(keyword_ids)
                return processed_keywords
                
            except Exception as e:
                logger.error(f"Error in batch keyword insertion: {str(e)}")
                # Session is automatically closed by context manager
    except Exception as outer_e:
        logger.error(f"Outer error in batch keyword insertion: {str(outer_e)}")
    
    # Fall back to individual insertion logic if batch insertion failed
    # Use a new session to avoid any issues with the previous session
    processed_keywords = 0
    logger.info("Falling back to individual keyword insertion")
    
    # Use a completely separate procedure that creates a new session for each keyword
    # to avoid any transaction conflicts or greenlet_spawn errors
    for keyword_text in keywords:
        keyword_id = None
        
        # Step 1: Create or get the keyword
        try:
            async with get_db_session() as keyword_session:
                async with keyword_session.begin():
                    # Use PostgreSQL-specific insert with ON CONFLICT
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
                    
                    # If keyword_id is None, it means the keyword already exists, so get its ID
                    if keyword_id is None:
                        stmt = select(Keyword.id).where(
                            Keyword.keyword_text == keyword_text,
                            Keyword.language == language
                        )
                        result = await keyword_session.execute(stmt)
                        keyword_id = result.scalar_one()
        except Exception as e:
            logger.error(f"Error creating/finding keyword '{keyword_text}': {str(e)}")
            continue  # Skip to next keyword on error
        
        if not keyword_id:
            logger.warning(f"Failed to create or find keyword: {keyword_text}")
            continue  # Skip to next keyword if we couldn't get an ID
            
        # Step 2: Create competitor keyword association if needed
        snapshot = None
        if source == 'competitor':
            try:
                async with get_db_session() as snapshot_session:
                    async with snapshot_session.begin():
                        snapshot = await snapshot_session.get(CompetitorSnapshot, snapshot_id)
                        
                        if snapshot:
                            # Use the model directly with the correct constraint name
                            snapshot_keyword_stmt = (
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
                            await snapshot_session.execute(snapshot_keyword_stmt)
            except Exception as e:
                logger.error(f"Error linking competitor snapshot for keyword '{keyword_text}': {str(e)}")
                # Continue to brief association even if competitor association fails
        
        # Step 3: Create brief-keyword association
        try:
            async with get_db_session() as brief_session:
                async with brief_session.begin():
                    now = datetime.now(UTC)
                    stmt = (
                        pg_insert(BriefKeyword)
                        .values(
                            brief_id=brief_id,
                            keyword_id=keyword_id,
                            source=source,
                            is_primary=False,
                            suggested=False,
                            ai_suggested=True,
                            created_at=now,
                            updated_at=now,
                            is_deleted=False
                        )
                        .on_conflict_do_nothing(
                            constraint='uq_brief_keyword'
                        )
                    )
                    await brief_session.execute(stmt)
                    
                    # Success!
                    processed_keywords += 1
                    logger.debug(f"Successfully processed keyword: {keyword_text}")
        except Exception as e:
            logger.error(f"Error linking brief for keyword '{keyword_text}': {str(e)}")
            # Continue to next keyword
    
    return processed_keywords

async def _process_snapshot_extraction(snapshot_id: int, brief_id: int, source: str, worker_ctx: Dict[str, Any] = None) -> str:
    """
    Process keyword extraction for a single snapshot.
    
    Args:
        snapshot_id: ID of the snapshot
        brief_id: ID of the brief
        source: Source of the keywords (tracked_page or competitor)
        worker_ctx: Optional worker context for service sharing
        
    Returns:
        str: Result message
    """
    # Use optimized transaction pattern for initial queries
    async with optimized_transaction_pattern() as session:
        # Get the snapshot and brief data
        snapshot = None
        brief = None
        has_existing_keywords = False
        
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
                    ).limit(1)

                result = await session.execute(stmt)
                has_existing_keywords = result.scalar_one_or_none() is not None
            
            # Get the brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief with id {brief_id} not found")
        
        # Early return if already processed
        if has_existing_keywords:
            return f"Keywords already extracted for snapshot {snapshot_id}"
        
        # Check for markdown content
        if not snapshot.markdown_content:
            logger.warning(f"No markdown content found for snapshot {snapshot_id}")
            return "No markdown content found"
        
        # Extract keywords with AI
        keywords = await _extract_keywords_with_ai(
            markdown_content=snapshot.markdown_content,
            focus_keyword=brief.focus_keyword,
            language=brief.language.value,
            worker_ctx=worker_ctx
        )
        
        # Store keywords in database
        processed_keywords = await _store_keywords_in_database(
            keywords=keywords,
            brief_id=brief_id,
            snapshot_id=snapshot_id,
            source=source,
            language=brief.language.value.lower()
        )
        
        return f"Successfully extracted {processed_keywords} keywords from {source} snapshot {snapshot_id}"

async def extract_keywords_from_snapshot(ctx: Worker, snapshot_id: int, brief_id: int, source: str = 'tracked_page'):
    """Extract keywords from a snapshot with optimized DB handling."""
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
        
        # Process the snapshot with progress updates
        result = await _process_snapshot_extraction(snapshot_id, brief_id, source, worker_ctx=ctx)
        
        # Update task status if Redis is available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_extraction",
                result=result
            )
        
        return result
    except Retry as retry_error:
        # This is a special case for retryable errors - we need to let ARQ handle it
        try:
            # Try to access defer attribute but handle the case when it doesn't exist
            defer_value = getattr(retry_error, 'defer', None)
            if defer_value:
                log.warning(f"Retryable error with {defer_value}s delay for snapshot_id {snapshot_id}")
            else:
                log.warning(f"Retryable error (no defer value) for snapshot_id {snapshot_id}")
        except Exception:
            log.warning(f"Retryable error (attribute access error) for snapshot_id {snapshot_id}")
        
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
        log.error(f"Error in keyword extraction: {str(e)} - for snapshot_id {snapshot_id}")
        
        # Update Redis status if available
        if redis:
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="failed",
                error=str(e)
            )
        
        # If it's a Retry, let ARQ handle it, otherwise wrap in a more informative exception
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def extract_keywords(ctx: Worker, brief_id: int):
    """
    Extract keywords for a brief with optimized batching and concurrency.
    """
    logger.info(f"Extracting keywords for brief: {brief_id}")
    redis = ctx['redis']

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
                        )
                        session.add(focus_keyword)
                    # Commit happens automatically when block ends
        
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
        
        # Step 3: Submit extraction jobs
        # IMPROVEMENT 2: Create job submission batches with optimization parameters
        max_concurrent_jobs = 10  # Adjust based on your system capacity
        job_submission_timeout = 300  # 5 minutes total for all job submissions
        
        # IMPROVEMENT 3: Function to batch submit keyword extraction jobs
        async def batch_submit_extraction_jobs(
            items, 
            job_type, 
            batch_size=5, 
            source='tracked_page'
        ):
            """Submit jobs in batches and collect job handles"""
            all_jobs = []
            
            # Process items in batches to avoid flooding the queue
            for i in range(0, len(items), batch_size):
                batch = items[i:i + batch_size]
                batch_jobs = []
                
                # Create semaphore to limit concurrent job submission
                semaphore = asyncio.Semaphore(max_concurrent_jobs)
                
                # Define job submission with retry and error handling
                async def submit_job_with_retry(item):
                    async with semaphore:  # Limit concurrent submissions
                        retry_count = 0
                        max_retries = MAX_RETRIES
                        job = None
                        
                        # Use a new session for each job submission
                        async with optimized_transaction_pattern() as job_session:
                            while retry_count < max_retries and job is None:
                                try:
                                    # Get appropriate snapshot based on item type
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
                                            # Check if competitor is blacklisted
                                            is_black_listed = False
                                            for domain_name in settings.DOMAIN_BLACKLIST:
                                                if domain_name in item.url:
                                                    is_black_listed = True
                                                    break
                                            if is_black_listed:
                                                logger.info(f"Competitor page {item.url} is black listed, skipping keyword extraction")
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
                                        logger.info(f"Job already queued for {job_type} {item.id}")
                                        # Create a pseudo-job reference for tracking
                                        return {"already_queued": True, "item_id": item.id}
                                    
                                    logger.info(f"Successfully queued extraction job for {job_type} {item.id}")
                                    return job
                                    
                                except Exception as e:
                                    retry_count += 1
                                    wait_time = min(2 ** retry_count, 30)  # Exponential backoff, max 30 sec
                                    logger.error(f"Error enqueueing job (attempt {retry_count}/{max_retries}): {str(e)}")
                                    await asyncio.sleep(wait_time)
                            
                            if job is None:
                                logger.error(f"Failed to enqueue job for {job_type} {item.id} after {max_retries} attempts")
                                return None
                
                # Submit jobs for this batch concurrently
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

        # IMPROVEMENT 4: Submit jobs in parallel for different sources
        submit_tasks = []
        
        # Queue tracked page extraction
        if tracked_pages:
            submit_tasks.append(batch_submit_extraction_jobs(
                tracked_pages, 'tracked_page', batch_size=5, source='tracked_page'
            ))
        
        # Queue competitor extraction
        if competitors:
            submit_tasks.append(batch_submit_extraction_jobs(
                competitors, 'competitor', batch_size=5, source='competitor'
            ))
            
        # Queue SEMrush related keywords
        semrush_job = await redis.enqueue_job(
            "get_related_keywords_semrush",
            brief_id,
            _queue_name=queue_name,
            _job_id=f"related_keywords_semrush_{brief_id}"
        )
        
        # Wait for all job submissions with timeout
        try:
            submission_results = await asyncio.wait_for(
                asyncio.gather(*submit_tasks, return_exceptions=True),
                timeout=job_submission_timeout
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
                logger.error("Failed to queue job for getting related keywords")
            
            logger.info(f"Successfully queued {len(extraction_jobs)} extraction jobs")
        except asyncio.TimeoutError:
            logger.error(f"Timed out submitting extraction jobs after {job_submission_timeout} seconds")
            extraction_jobs = []
        
        # Step 4: Process job results
        # IMPROVEMENT 5: Wait for results in batches with proper error handling
        batch_size = 10  # Process results in batches of 10
        results_timeout = 600  # 10 minutes total to wait for all results
        
        # Only process actual ARQ jobs (not pseudo-job references)
        actual_jobs = [job for job in extraction_jobs if not isinstance(job, dict)]
        
        try:
            # Use our utility function for batch job result processing
            from src.app.core.worker.utils import get_batch_job_results
            
            batch_results = await get_batch_job_results(
                jobs=actual_jobs,
                batch_size=batch_size,
                timeout_per_batch=results_timeout,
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
            
            # Summary object for metadata
            result = {
                "completed": completed,
                "failed": failed,
                "total": len(actual_jobs)
            }
            
        except Exception as e:
            logger.error(f"Error waiting for extraction jobs: {str(e)}")
            result = {
                "error": str(e),
                "status": "failed"
            }
        
        # Step 5: Process additional tasks
        # Initialize gap calculation job to None
        gap_job = None
        
        # Try to enqueue gap calculation
        try:
            # Enqueue competitor usage and gap calculation
            gap_job = await redis.enqueue_job(
                "calculate_competitor_usage_and_gap",
                brief_id,
                _queue_name=queue_name,
                _job_id=f"gap_calculation_{brief_id}"
            )
        except Exception as e:
            logger.error(f"Failed to enqueue gap calculation: {str(e)}")
        
        # Wait for gap calculation to complete (required for scoring)
        if gap_job:
            try:
                # Replace direct result call with our timeout wrapper
                result = await wait_for_job_with_timeout(
                    gap_job, 
                    timeout=180, 
                    default_value={"status": "timeout", "message": "Gap calculation timed out"}
                )
                logger.info("Competitor usage and gap calculation completed")
            except Exception as e:
                logger.error(f"Failed to calculate competitor usage and gap: {str(e)}")
        
        # Step 6: Score keywords
        score_job = await redis.enqueue_job(
            "score_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=f"score_keywords_{brief_id}"
        )
        
        if score_job:
            try:
                # Replace direct result call with our timeout wrapper
                result = await wait_for_job_with_timeout(
                    score_job, 
                    timeout=180, 
                    default_value={"status": "timeout", "message": "Keyword scoring timed out"}
                )
                logger.info("Keyword scoring completed")
            except Exception as e:
                logger.error(f"Failed to score keywords: {str(e)}")
        else:
            logger.error("Failed to queue job for scoring keywords")
        
        # Step 7: Update brief metadata in a final transaction
        async with optimized_transaction_pattern() as session:
            # Step 7a: Fetch the latest brief data
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
            
            # Step 7b: Prepare metadata - Safely handle brief.brief_metadata
            existing_metadata = {}
            if brief.brief_metadata:
                if isinstance(brief.brief_metadata, dict):
                    existing_metadata = brief.brief_metadata
                elif isinstance(brief.brief_metadata, str):
                    # Try to parse it as JSON if it's a string
                    try:
                        existing_metadata = json.loads(brief.brief_metadata)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                else:
                    logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
            
            metadata = {
                **existing_metadata,
                "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                "keyword_extraction_results": result if isinstance(result, dict) else {"status": "error", "message": str(result)}
            }
            
            # Step 7c: Update with a new transaction
            async with session.begin():
                # Refresh the brief in case it was modified
                brief = await session.get(Brief, brief_id)
                if brief:
                    brief.brief_metadata = metadata
        
        return f"✅ Successfully extracted keywords"
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        if isinstance(e, Retry):
            raise
        raise Exception(f"Failed to extract keywords: {str(e)}")

async def calculate_competitor_usage_and_gap(ctx: Worker, brief_id: int):
    """Calculate competitor usage and gap with optimized DB access."""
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

async def get_related_keywords_semrush(ctx: Worker, brief_id: int):
    """Get related keywords from Semrush with circuit breaker and optimized DB access."""
    logger.info(f"Getting semrush related keywords for brief {brief_id}")
    
    # Get Redis client from worker context
    redis = ctx['redis']
    # Create a dedicated task key for this operation
    semrush_task_key = f"task:brief_{brief_id}:semrush_keywords"
    
    try:
        # Delete any existing key to avoid type conflicts
        if await redis.exists(semrush_task_key):
            key_type = await redis.type(semrush_task_key)
            if key_type.decode('utf-8') != 'hash':
                logger.warning(f"Existing semrush task key has wrong type: {key_type}, recreating")
                await redis.delete(semrush_task_key)
        
        # Initialize the task in Redis using safe helper
        await safe_hmset(
            redis=redis,
            key=semrush_task_key,
            mapping={
                "name": "semrush_keywords",
                "brief_id": str(brief_id),
                "status": "running",
                "progress": "10",
                "start_time": str(datetime.now(UTC).timestamp())
            },
            expire_seconds=3600  # 1 hour TTL
        )
        
        # Define a dedicated progress update function
        async def update_semrush_progress(progress_value):
            """Update progress for Semrush task with error handling."""
            try:
                # Use is_valid_key_type to check key type before operations
                if await is_valid_key_type(redis, semrush_task_key, "hash"):
                    # Use safe_hset for better error handling
                    await safe_hset(
                        redis=redis,
                        key=semrush_task_key,
                        field="progress",
                        value=str(progress_value)
                    )
                else:
                    # If key is wrong type, recreate it with correct type
                    logger.warning(f"Semrush task key has wrong type, recreating")
                    await safe_hmset(
                        redis=redis,
                        key=semrush_task_key,
                        mapping={
                            "name": "semrush_keywords",
                            "brief_id": str(brief_id),
                            "status": "running",
                            "progress": str(progress_value)
                        }
                    )
            except Exception as e:
                logger.error(f"Error updating Semrush progress: {str(e)}")
        
        # Step 1: Get brief with minimal transaction
        async with get_db_session() as session:
            async with session.begin():
                brief = await session.get(Brief, brief_id)
                if not brief:
                    raise ValueError(f"Brief {brief_id} not found")
                
                # Update brief metadata to indicate processing started
                brief.brief_metadata = {
                    **(brief.brief_metadata or {}),
                    "semrush_keywords_started_at": datetime.now(UTC).isoformat(),
                    "semrush_keywords_status": "processing"
                }
        
        await update_semrush_progress(20)
        
        # Step 2: Initialize services without holding transaction
        semrush_service = ctx.get('semrush_service')
        if not semrush_service:
            # Create circuit breaker if not in context
            if 'semrush_circuit' not in ctx:
                ctx['semrush_circuit'] = CircuitBreaker(
                    name="semrush-api",
                    failure_threshold=5,
                    recovery_timeout=30,
                    timeout=HTTP_TIMEOUT
                )
                logger.info("Created new circuit breaker for Semrush service")
            
            # Create service with circuit breaker
            semrush_service = SemrushService(worker_ctx=ctx)
            ctx['semrush_service'] = semrush_service
            logger.info("Created new Semrush service instance with circuit breaker")
        
        await update_semrush_progress(30)
        
        # Step 3: Make API call with circuit breaker protection
        request = SemrushKeywordRequest(
            keyword=brief.focus_keyword,
            database=brief.country.value.lower(),
            keyword_count=settings.SEMRUSH_RELATED_KEYWORD_COUNT
        )
        
        logger.info(f"Requesting Semrush keywords for brief {brief_id} with query: {brief.focus_keyword}")
        related_keywords = await semrush_service.get_related_keywords(request)
        
        if related_keywords.error:
            logger.error(f"Error getting semrush related keywords: {related_keywords.error}")
            # Use update_task_status instead of direct hset calls
            await update_task_status(
                redis=redis,
                task_key=semrush_task_key,
                status="error",
                error=str(related_keywords.error)
            )
            raise Exception(f"Semrush API error: {related_keywords.error}")
        
        await update_semrush_progress(50)
        
        # Step 4: Filter and process keywords
        filtered_keywords = []
        for kw in related_keywords.data:
            if not any(brand.lower() in kw["keyword"].lower() for brand in settings.BRAND_NAMES):
                filtered_keywords.append(kw)
        
        logger.info(f"Found {len(filtered_keywords)} non-branded keywords")
        await update_semrush_progress(60)
        
        # Step 5: Process keywords in batches
        batch_size = 50
        total_keywords = len(filtered_keywords)
        processed_count = 0
        successful_count = 0
        error_count = 0
        
        for i in range(0, total_keywords, batch_size):
            batch = filtered_keywords[i:i + batch_size]
            retry_count = 0
            max_retries = 3
            
            # Update progress proportionally based on batch progress
            progress_value = 60 + int((i / total_keywords) * 30)
            await update_semrush_progress(min(progress_value, 89))
            
            while retry_count <= max_retries:
                try:
                    async with get_db_session() as session:
                        async with session.begin():
                            # Step 5a: Process keywords to get their IDs first
                            keyword_ids = []
                            for keyword_data in batch:
                                keyword_text = keyword_data["keyword"].lower().strip()
                                
                                # Use PostgreSQL-specific insert with ON CONFLICT
                                keyword_stmt = (
                                    pg_insert(Keyword)
                                    .values(
                                        keyword_text=keyword_text,
                                        language=brief.language.value.lower(),
                                        volume=keyword_data.get("volume", 0),
                                        kd=keyword_data.get("kd", 0),
                                        created_at=datetime.now(UTC),
                                        updated_at=datetime.now(UTC),
                                        is_deleted=False
                                    )
                                    .on_conflict_do_nothing(
                                        constraint='uq_keyword_text_language'
                                    )
                                    .returning(Keyword.id)
                                )
                                result = await session.execute(keyword_stmt)
                                keyword_id = result.scalar_one_or_none()
                                
                                # If keyword_id is None, it means the keyword already exists, so get its ID
                                if keyword_id is None:
                                    stmt = select(Keyword.id).where(
                                        Keyword.keyword_text == keyword_text,
                                        Keyword.language == brief.language.value.lower()
                                    )
                                    result = await session.execute(stmt)
                                    keyword_id = result.scalar_one()
                                
                                if keyword_id:
                                    keyword_ids.append((keyword_id, keyword_data))
                            
                            # Step 5b: Now create brief-keyword associations using ON CONFLICT DO NOTHING
                            now = datetime.now(UTC)
                            brief_keyword_values = [
                                {
                                    "brief_id": brief_id,
                                    "keyword_id": keyword_id,
                                    "volume": keyword_data.get("volume", 0),
                                    "kd": keyword_data.get("kd", 0),
                                    "source": "semrush",
                                    "is_primary": False,
                                    "suggested": False,
                                    "ai_suggested": False,
                                    "created_at": now,
                                    "updated_at": now,
                                    "is_deleted": False
                                }
                                for keyword_id, keyword_data in keyword_ids
                            ]
                            
                            if brief_keyword_values:
                                # Use the new utility function for better error handling
                                await bulk_insert_with_conflict_handling(
                                    session=session,
                                    table=BriefKeyword.__table__,
                                    values=brief_keyword_values,
                                    unique_constraint='uq_brief_keyword'
                                )
                            
                            successful_count += len(batch)
                            break  # Exit retry loop on success
                            
                except Exception as e:
                    retry_count += 1
                    error_count += len(batch)
                    # Enhanced error logging with detailed information
                    error_type = type(e).__name__
                    error_msg = str(e)
                    logger.error(f"Error processing keyword batch: {error_type}: {error_msg}, retry {retry_count}/{max_retries}")
                    
                    # Log more details about the batch for debugging
                    if hasattr(e, '__cause__') and e.__cause__:
                        logger.error(f"Caused by: {str(e.__cause__)}")
                    
                    # Log the first few keywords that might be causing issues
                    sample_keywords = [kw["keyword"] for kw in batch[:5]]
                    logger.error(f"Problematic batch sample: {sample_keywords}")
                    
                    # Log database constraint details for violations
                    if "UniqueViolation" in error_type or "unique constraint" in error_msg.lower():
                        if "brief_id" in error_msg and "keyword_id" in error_msg:
                            # Try to extract the violating IDs
                            import re
                            id_match = re.search(r"Key \(brief_id, keyword_id\)=\((\d+), (\d+)\)", error_msg)
                            if id_match:
                                b_id, k_id = id_match.groups()
                                logger.error(f"Unique constraint violation for brief_id={b_id}, keyword_id={k_id}")
                    
                    if retry_count > max_retries:
                        logger.error(f"Max retries reached, skipping batch of {len(batch)} keywords")
                        break
                    await asyncio.sleep(1)  # Small delay before retry
            
            processed_count += len(batch)
            if i + batch_size < total_keywords:
                await asyncio.sleep(0.5)
        
        # Mark as completed with 100% progress using update_task_status
        await update_task_status(
            redis=redis,
            task_key=semrush_task_key,
            status="completed",
            progress=100,
            metadata={
                "end_time": str(datetime.now(UTC).timestamp())
            }
        )
        
        # Step 6: Update brief metadata with completion status
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "semrush_keywords_completed_at": datetime.now(UTC).isoformat(),
                            "semrush_keywords_status": "completed",
                            "semrush_keywords_stats": {
                                "total_processed": processed_count,
                                "successful": successful_count,
                                "errors": error_count
                            }
                        }
        except SQLAlchemyError as e:
            logger.error(f"Error updating brief metadata: {str(e)}")
            # Don't raise here as the main task was completed
        
        logger.info(f"Completed processing {successful_count}/{total_keywords} keywords for brief {brief_id}")
        return f"✅ Successfully processed {successful_count} Semrush keywords for brief {brief_id}"
        
    except Exception as e:
        error_msg = f"Error processing Semrush keywords for brief {brief_id}: {str(e)}"
        logger.error(error_msg)
        
        # Update Redis task status to error using update_task_status
        try:
            await update_task_status(
                redis=redis,
                task_key=semrush_task_key,
                status="error",
                error=str(e)
            )
        except Exception as redis_error:
            logger.error(f"Failed to update Redis task status: {str(redis_error)}")
        
        # Update brief metadata with error status
        try:
            async with get_db_session() as session:
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = {
                            **(brief.brief_metadata or {}),
                            "semrush_keywords_completed_at": datetime.now(UTC).isoformat(),
                            "semrush_keywords_status": "error",
                            "semrush_keywords_error": str(e)
                        }
        except Exception as metadata_error:
            logger.error(f"Failed to update brief metadata with error: {str(metadata_error)}")
        
        # Determine if we should retry based on the error type
        error_str = str(e).lower()
        if isinstance(e, SQLAlchemyError) or "deadlock" in error_str:
            raise Retry(defer=RETRY_DELAY)
        if "timeout" in error_str or "rate limit" in error_str:
            raise Retry(defer=RETRY_DELAY * 2)  # Longer delay for timeouts
        raise

async def get_google_autocomplete_suggestions(ctx: Worker, brief_id: int):
    # Original get_google_autocomplete_suggestions from keyword_extraction.py (Line 212)
    logger.info(f"Getting autocomplete suggestions for: {brief_id}")
    try:
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief with id {brief_id} not found")
            service = ctx.get('serp_service')
            if not service:
                raise ValueError("SERP service not configured")
            # async with session.begin():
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

            keyword_ids = []
            for keyword_data in response.keywords:
                keyword_text = keyword_data.strip().lower()

                try:
                    stmt = (
                        pg_insert(Keyword)
                        .values(
                            keyword_text=keyword_text,
                            language=brief.language.value.lower(),
                            volume=None,
                            kd=None,
                            score=None,
                            competitor_usage=None,
                            created_at=datetime.now(UTC),
                            updated_at=datetime.now(UTC)
                        )
                        .on_conflict_do_nothing(
                            constraint='uq_keyword_text_language'
                        )
                        .returning(Keyword.id)
                    )
                    result = await session.execute(stmt)
                    keyword_id = result.scalar_one_or_none()
                    # If keyword_id is None, it means the keyword already exists, so get its ID
                    if keyword_id is None:
                        stmt = select(Keyword.id).where(Keyword.keyword_text == keyword_text)
                        result = await session.execute(stmt)
                        keyword_id = result.scalar_one()
                    logger.debug(f"Created new keyword: {keyword_text}")
                except Exception as e:
                    logger.error(f"Error creating keyword {keyword_text}: {e}")
                    raise
                
                stmt = (
                    pg_insert(BriefKeyword)
                    .values(
                        brief_id=brief_id,
                        keyword_id=keyword_id,
                        created_at=datetime.now(UTC),
                        updated_at=datetime.now(UTC)
                    )
                    .on_conflict_do_nothing(
                        constraint='uq_brief_keyword'
                    )
                )
                await session.execute(stmt)
                logger.debug(f"Created new brief-keyword link for: {keyword_text}")
                keyword_ids.append(keyword_id)

            await session.commit()
            logger.info(f"Successfully fetched {len(keyword_ids)} keywords google autocomplete for brief {brief_id}")
            return keyword_ids
    except Exception as e:
        logger.error(f"Error getting autocomplete suggestions: {str(e)}")
        raise

async def score_keywords(ctx: Worker, brief_id: int):
    # Original score_keywords from keyword_extraction.py (Line 1097)

    logger.info(f"Scoring keywords for brief {brief_id}")
    try:
        async with get_db_session() as session:
            # get brief
            stmt = select(Brief).where(Brief.id == brief_id)
            result = await session.execute(stmt)
            brief = result.scalar_one_or_none()
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id, BriefKeyword.is_primary.is_(True))
            result = await session.execute(stmt)
            primary_keyword = result.scalar_one_or_none()
            if not primary_keyword:
                raise ValueError(f"No primary keyword found for brief {brief_id}")
                primary_intent = None
            else:
                primary_intent = primary_keyword.intent

            # get keywords
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id)
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            for keyword in keywords:
                if primary_intent and keyword.intent:
                    intent_score = 1 if any(intent in keyword.intent for intent in primary_intent) else 0
                else:
                    intent_score = 0
                volume_score = keyword.volume if keyword.volume else 0
                volume_score = np.log10(volume_score + 1)/6
                # cosine_similarity_score = max(keyword.cosine_similarity - 0.4, 0)/0.6
                if keyword.competitor_usage and "competitor_usage" in keyword.competitor_usage and "domestic_usage" in keyword.competitor_usage:
                    gap = any(keyword.competitor_usage["competitor_usage"]) and keyword.competitor_usage["domestic_usage"] == 0
                else:
                    gap = 0
                score = np.dot([intent_score, volume_score, gap],
                                settings.KEYWORD_SCORING_WEIGHTS)
                keyword.score = score
            await session.commit()

            # mark top 100 keywords as suggested
            stmt = select(BriefKeyword).where(BriefKeyword.brief_id == brief_id).order_by(BriefKeyword.score.desc()).limit(100)
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.error(f"No keywords found for brief {brief_id}")
                raise ValueError(f"No keywords found for brief {brief_id}")
            for keyword in keywords:
                keyword.suggested = True
                keyword.ai_suggested = True
                session.add(keyword)
            await session.commit()
            logger.info(f"Scored keywords for brief {brief_id}")
            return f"Scored keywords for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error scoring keywords for brief {brief_id}: {str(e)}")
        raise

async def get_keyword_data_from_semrush(ctx: Worker, brief_id: int, keyword_ids: list[int] = None):
    # Original get_keyword_data_from_semrush from keyword_extraction.py (Line 879)

    logger.debug(f"Getting keyword data for brief {brief_id} and {len(keyword_ids)} keywords")
    try:
        async with get_db_session() as session:
            brief = await session.get(Brief, brief_id)
            if not brief:
                logger.info(f"No brief found for ID {brief_id}")
                raise ValueError(f"No brief found for ID {brief_id}")

            # get keywords from db
            stmt = select(Keyword).filter(Keyword.id.in_(keyword_ids))
            result = await session.execute(stmt)
            keywords = result.scalars().all()
            if not keywords:
                logger.info(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keywords found for brief {brief_id} and keywords {keyword_ids}")
            request = SemrushKeywordDataRequest(
                keywords=[keyword.keyword_text for keyword in keywords],
                database=brief.country.value.lower()
            )
            semrush_service = ctx.get('semrush_service')
            if not semrush_service:
                raise ValueError("Semrush service not configured")
            
            try:
                # Try to get real data from Semrush API
                response = await semrush_service.get_keyword_data(request)
            except Exception as api_error:
                logger.error(f"Error from Semrush API: {str(api_error)}")
                raise ValueError(f"Failed to get keyword data from Semrush API: {str(api_error)}")
            
            if not response:
                logger.info(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
                raise ValueError(f"No keyword data found for brief {brief_id} and keywords {keyword_ids}")
            if response.error:
                logger.error(f"Error getting keyword data for brief {brief_id}: {response.error}")
                raise ValueError(f"Error getting keyword data from Semrush API: {response.error}")
            
            # store keyword data in db
            for keyword in response.data:
                keyword_text = keyword["keyword"]
                stmt = (
                    select(Keyword)
                    .join(BriefKeyword, Keyword.id == BriefKeyword.keyword_id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_keyword = result.scalar_one_or_none()
                if not db_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_keyword.volume = keyword["volume"]
                db_keyword.kd = keyword["kd"]

                stmt = (
                    select(BriefKeyword)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(
                        BriefKeyword.brief_id == brief_id,
                        Keyword.keyword_text == keyword_text,
                    )
                )
                result = await session.execute(stmt)
                db_brief_keyword = result.scalar_one_or_none()
                if not db_brief_keyword:
                    raise ValueError(f"Keyword {keyword_text} not found")
                db_brief_keyword.volume = keyword["volume"]
                db_brief_keyword.kd = keyword["kd"]
                db_brief_keyword.intent = keyword["intents"]
            await session.commit()
            logger.info(f"Stored keyword data for brief {brief_id}")
            return f"Stored keyword data for brief {brief_id}"
    except SQLAlchemyError as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Error getting keyword data for brief {brief_id}: {str(e)}")
        raise
    return "ok"

async def process_keyword_extraction_for_graph(redis: Redis, brief_id: int) -> Dict[str, Any]:
    """
    Process keyword extraction for a brief using graph-based approach with progress tracking.
    """
    logger.info(f"Processing keyword extraction for brief {brief_id}")
    
    # Initialize progress tracking for the task
    graph_key = f"task_graph:brief_{brief_id}"
    task_key = f"task:brief_{brief_id}:keyword_extraction"
    
    # Initialize task status with the centralized status update function
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name="keyword_extraction"
    )
    
    try:
        # Generate a deterministic job ID
        job_id = get_deterministic_job_id("full_keyword_extraction", brief_id)
        
        # Update progress to 10% with our helper function
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_extraction"
        )
        
        # Enqueue job with proper error handling
        job = await redis.enqueue_job(
            "extract_keywords",
            brief_id,
            _queue_name=queue_name,
            _job_id=job_id
        )
        
        if job is None:
            # Check job status using our safer method
            job_status = await get_job_status_safely(job_id, redis, default_status="unknown")
            logger.info(f"Keyword extraction job for brief {brief_id} already exists with status: {job_status}")
            
            # Update status using helper function
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="running",
                progress=10,
                task_name="keyword_extraction",
                metadata={
                    "message": f"Job already in queue with status: {job_status}",
                    "job_id": job_id
                }
            )
            return {"status": "job_already_in_queue", "brief_id": brief_id, "job_status": job_status}
        
        # Update progress to 20%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_extraction"
        )
        
        # Wait for job with timeout and progress updates
        try:
            # Set up periodic progress updates with better error handling
            async def update_progress_periodically():
                """Update progress in Redis with proper type handling and improved logging."""
                progress = 20
                error_count = 0
                logger.info(f"Starting progress updates for task {task_key}")
                
                while progress < 90:
                    await asyncio.sleep(5)  # Check every 5 seconds
                    try:
                        logger.debug(f"Updating progress for {task_key} to {progress}%")
                        
                        # Run diagnostics on the task key to verify its state
                        if error_count > 0 or progress % 10 == 0:  # Every 10% or after an error
                            logger.info(f"Running diagnostics on task key {task_key}")
                            diagnostics = await diagnose_redis_key(redis, task_key)
                            if diagnostics["issues"]:
                                logger.warning(f"Found issues with task key: {diagnostics['issues']}")
                        
                        # Check if the task_key is valid before trying to update it
                        is_valid = await is_valid_key_type(redis, task_key, "hash")
                        if not is_valid:
                            # If key doesn't exist or is wrong type, recreate it
                            logger.warning(f"Task key {task_key} is not a hash or doesn't exist, recreating")
                            # Delete if exists (regardless of type)
                            if await redis.exists(task_key):
                                await redis.delete(task_key)
                                await asyncio.sleep(0.1)  # Small delay to ensure deletion completes
                            
                            # Reinitialize the key with proper hash type
                            await safe_hmset(
                                redis=redis,
                                key=task_key,
                                mapping={
                                    "status": "running",
                                    "progress": str(progress),
                                    "name": "keyword_extraction",
                                    "start_time": str(datetime.now(UTC).timestamp()),
                                    "updated_at": str(datetime.now(UTC).timestamp()),
                                    "brief_id": str(brief_id)
                                },
                                expire_seconds=3600  # 1 hour TTL
                            )
                            logger.info(f"Successfully recreated task key {task_key}")
                        
                        # Check job status with detailed logging
                        logger.debug(f"Checking job status for job ID: {job_id}")
                        job_status = None
                        try:
                            job_status = await get_job_status_safely(job_id, redis, "unknown")
                            logger.debug(f"Job {job_id} status: {job_status}")
                            
                            # If job_status is "serialized" or "binary", it means we have data but can't decode it
                            # This generally indicates the job is running but we can't parse the status exactly
                            if job_status in ["serialized", "binary"]:
                                # Get raw data to log it for troubleshooting
                                try:
                                    job_key = f"arq:job:{job_id}"
                                    raw_data = await redis.get(job_key)
                                    logger.debug(f"Job {job_id} has binary data of length {len(raw_data) if raw_data else 'unknown'}")
                                    
                                    # Check if the job is in the active queue
                                    job_in_active_queue = await redis.zscore("arq:queue", job_id)
                                    if job_in_active_queue is not None:
                                        logger.info(f"Job {job_id} is in active queue with score {job_in_active_queue}")
                                        # Continue as normal - job is queued but not completed
                                    else:
                                        # Job might be running or completed, try to check for result
                                        result_key = f"arq:result:{job_id}"
                                        result_exists = await redis.exists(result_key)
                                        if result_exists:
                                            logger.info(f"Job {job_id} has a result, treating as complete")
                                            job_status = "complete"
                                except Exception as e:
                                    logger.warning(f"Error checking additional job status info: {str(e)}")
                            
                            # Also run diagnostics on ARQ job key for better troubleshooting
                            if error_count > 0 or progress % 20 == 0:  # Every 20% or after an error
                                job_key = f"arq:job:{job_id}"
                                logger.info(f"Running diagnostics on job key {job_key}")
                                job_diagnostics = await diagnose_redis_key(redis, job_key)
                                if job_diagnostics["issues"]:
                                    logger.warning(f"Found issues with job key: {job_diagnostics['issues']}")
                            
                        except Exception as job_status_error:
                            logger.error(f"Error getting job status: {type(job_status_error).__name__}: {str(job_status_error)}")
                            # Trace back the error with stack trace
                            import traceback
                            logger.error(f"Traceback: {traceback.format_exc()}")
                            
                            # Try to diagnose the job key directly
                            job_key = f"arq:job:{job_id}"
                            logger.info(f"Running diagnostics on job key {job_key} after error")
                            await diagnose_redis_key(redis, job_key)
                        
                        if job_status == 'complete':
                            # Update to 90% when job completes
                            logger.info(f"Job {job_id} completed. Updating progress to 90%")
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="running",
                                progress=90,
                                task_name="keyword_extraction",
                                metadata={"job_status": "complete"}
                            )
                            return
                        elif job_status == 'failed':
                            # Mark as failed
                            logger.warning(f"Job {job_id} failed. Updating task status to failed")
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="failed",
                                progress=progress,
                                task_name="keyword_extraction",
                                error="Job failed",
                                metadata={"job_status": "failed"}
                            )
                            return
                        
                        # Increment progress
                        progress += 2
                        progress = min(progress, 89)  # Cap at 89% until complete
                        
                        # Use the update_task_status helper for safer Redis operations
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            progress=progress,
                            task_name="keyword_extraction"
                        )
                        
                        # Reset error count on successful update
                        if error_count > 0:
                            logger.info(f"Progress update succeeded after {error_count} previous errors")
                            error_count = 0
                            
                    except Exception as e:
                        error_count += 1
                        error_type = type(e).__name__
                        
                        # Enhanced error logging with more context
                        logger.error(f"Error updating progress ({error_count}): {error_type}: {str(e)}")
                        
                        # Add stack trace for better debugging
                        import traceback
                        logger.error(f"Stack trace: {traceback.format_exc()}")
                        
                        # Run comprehensive diagnostics on the Redis key
                        logger.info(f"Running comprehensive diagnostics on task key {task_key} after error")
                        await diagnose_redis_key(redis, task_key)
                        
                        # Also check the ARQ job key
                        job_key = f"arq:job:{job_id}"
                        logger.info(f"Running diagnostics on job key {job_key} after error")
                        await diagnose_redis_key(redis, job_key)
                        
                        # Try to diagnose specific Redis issues
                        if "WRONGTYPE" in str(e):
                            logger.warning(f"WRONGTYPE error detected for key {task_key}, attempting recovery")
                            try:
                                # Force delete and recreate on next iteration
                                await redis.delete(task_key)
                                logger.info(f"Successfully deleted key with wrong type: {task_key}")
                            except Exception as del_error:
                                logger.error(f"Error deleting key with wrong type: {str(del_error)}")
                        
                        # Add longer delay after errors to avoid log spam
                        backoff_time = min(10 * error_count, 60)  # Exponential backoff up to 60 seconds
                        logger.info(f"Backing off for {backoff_time} seconds before retrying")
                        await asyncio.sleep(backoff_time)
            
            # Start progress updater in background
            progress_task = asyncio.create_task(update_progress_periodically())
            
            # Wait for job with timeout
            result = await wait_for_job_with_timeout(job, WAIT_TIMEOUT, 
                                                  {"status": "timeout", "brief_id": brief_id})
            
            # Cancel progress task
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
            
            # Update progress to 100% for completed job
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_extraction",
                result=result
            )
            
        except asyncio.TimeoutError:
            logger.warning(f"Timeout waiting for keyword extraction job {job_id}")
            # Handle timeout status
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="timeout",
                progress=50,
                task_name="keyword_extraction",
                error="Job timed out waiting for completion"
            )
        
        # Process and store results using optimized DB pattern
        if result and isinstance(result, dict) and "status" not in result:
            try:
                # Update brief metadata to indicate keyword extraction is complete
                async with optimized_transaction_pattern() as session:
                    # Step 1: Query data with a short transaction
                    async with session.begin():
                        brief = await session.get(Brief, brief_id)
                        if not brief:
                            logger.error(f"Brief {brief_id} not found")
                            return {"status": "error", "message": f"Brief {brief_id} not found"}
                    
                    # Step 2: Prepare metadata - Safely handle brief.brief_metadata
                    existing_metadata = {}
                    if brief.brief_metadata:
                        if isinstance(brief.brief_metadata, dict):
                            existing_metadata = brief.brief_metadata
                        elif isinstance(brief.brief_metadata, str):
                            # Try to parse it as JSON if it's a string
                            try:
                                existing_metadata = json.loads(brief.brief_metadata)
                            except json.JSONDecodeError:
                                logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                        else:
                            logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
                    
                    metadata = {
                        **existing_metadata,
                        "keyword_extraction_completed_at": datetime.now(UTC).isoformat(),
                        "keyword_extraction_results": result if isinstance(result, dict) else {"status": "completed", "message": str(result)}
                    }
                    
                    # Step 3: Update with a new transaction
                    async with session.begin():
                        # Refresh the brief in case it was modified
                        brief = await session.get(Brief, brief_id)
                        if brief:
                            brief.brief_metadata = metadata
            except Exception as e:
                logger.error(f"Error updating brief metadata for keyword extraction: {str(e)}")
        
        return result
        
    except Exception as e:
        logger.error(f"Error in keyword extraction for brief {brief_id}: {str(e)}")
        # Update failure status in Redis
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name="keyword_extraction",
            error=str(e)
        )
        return {"status": "error", "message": str(e), "brief_id": brief_id}

async def process_keyword_placement_for_graph(ctx_or_redis: Union[Dict[str, Any], Redis], brief_id: int, force: bool = True) -> Dict[str, Any]:
    """
    Process keyword placement task with proper dependencies for the graph-based orchestrator.
    
    Args:
        ctx_or_redis: Either ARQ worker context dict or Redis client directly
        brief_id: ID of the brief to process
        force: If True, will recalculate placements even if they already exist
        
    Returns:
        Dict[str, Any]: Results of keyword placement processing
    """
    logger.info(f"Processing keyword placement for brief {brief_id}")
    
    # Handle both context dict and direct Redis client
    if isinstance(ctx_or_redis, dict):
        # Context dict case
        redis = ctx_or_redis.get('redis')
        if not redis:
            logger.error(f"Redis connection not found in context [brief_id={brief_id}]")
            return {"status": "error", "message": "Redis connection not found", "brief_id": brief_id}
    else:
        # Direct Redis client case
        redis = ctx_or_redis
        
    # Check if Redis is None
    if redis is None:
        logger.error(f"Redis client is None [brief_id={brief_id}]")
        return {"status": "error", "message": "Redis client is None", "brief_id": brief_id}
    
    # Initialize task status
    task_key = f"task:brief_{brief_id}:keyword_placement"
    
    # Use update_task_status for safer Redis operations
    await update_task_status(
        redis=redis,
        task_key=task_key,
        status="running",
        progress=0,
        task_name="keyword_placement"
    )
    
    try:
        # 1. Check for prerequisite completion - keyword extraction
        # This is implicitly handled by the TaskGraph dependencies,
        # but we can add an explicit check here
        
        extraction_key = f"task:brief_{brief_id}:keyword_extraction"
        
        # Run diagnostics on the prerequisite task key
        logger.info(f"Running diagnostics on prerequisite task {extraction_key}")
        extraction_diagnostics = await diagnose_redis_key(redis, extraction_key)
        if extraction_diagnostics["issues"]:
            logger.warning(f"Issues found with prerequisite task: {extraction_diagnostics['issues']}")
        
        # Use our utility to safely check task status with proper type handling
        extraction_status = await get_task_status_safely(redis, extraction_key, {})
        
        if not extraction_status or extraction_status.get("status") != "completed":
            logger.warning(f"Keyword extraction not completed for brief {brief_id}, status: {extraction_status}")
            
            # Update task status using helper
            await update_task_status(
                redis=redis,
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
        
        # Update progress to 10%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=10,
            task_name="keyword_placement"
        )
        
        # 2. Create a mock context with redis for the analyze_and_create_keyword_placements function
        from src.app.core.worker.tasks.insights_tasks import analyze_and_create_keyword_placements
        new_ctx = {"redis": redis}  # Create a new context for the insights task
        
        # Update progress to 20%
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="running",
            progress=20,
            task_name="keyword_placement"
        )
        
        # Generate a deterministic job ID for progress tracking
        job_id = get_deterministic_job_id("keyword_placement", brief_id)
        
        # 3. Force recalculation since this is part of the graph execution
        try:
            # Create progress tracking coroutine
            async def update_progress():
                """Update progress in Redis periodically."""
                progress = 20
                error_count = 0
                logger.info(f"Starting progress updates for placement task {task_key}")
                
                while progress < 90:
                    await asyncio.sleep(5)  # Check every 5 seconds
                    try:
                        logger.debug(f"Updating placement progress to {progress}%")
                        
                        # Run diagnostics periodically
                        if error_count > 0 or progress % 10 == 0:  # Every 10% or after errors
                            logger.info(f"Running diagnostics on placement task key {task_key}")
                            diagnostics = await diagnose_redis_key(redis, task_key)
                            if diagnostics["issues"]:
                                logger.warning(f"Found issues with placement task key: {diagnostics['issues']}")
                        
                        # First check if task_key is valid before trying to update it
                        is_valid = await is_valid_key_type(redis, task_key, "hash")
                        if not is_valid:
                            # If key doesn't exist or is wrong type, recreate it
                            logger.warning(f"Task key {task_key} is not a hash or doesn't exist, recreating")
                            # Delete if exists (regardless of type)
                            if await redis.exists(task_key):
                                await redis.delete(task_key)
                                await asyncio.sleep(0.1)  # Small delay to ensure deletion completes
                            
                            # Reinitialize the key with proper hash type
                            await safe_hmset(
                                redis=redis,
                                key=task_key,
                                mapping={
                                    "status": "running",
                                    "progress": str(progress),
                                    "name": "keyword_placement",
                                    "start_time": str(datetime.now(UTC).timestamp()),
                                    "updated_at": str(datetime.now(UTC).timestamp()),
                                    "brief_id": str(brief_id)
                                },
                                expire_seconds=3600  # 1 hour TTL
                            )
                            logger.info(f"Successfully recreated placement task key {task_key}")
                        
                        # Increment progress
                        progress += 2
                        progress = min(progress, 89)  # Cap at 89% until complete
                        
                        # Use update_task_status for safer Redis operations
                        await update_task_status(
                            redis=redis,
                            task_key=task_key,
                            status="running",
                            progress=progress,
                            task_name="keyword_placement"
                        )
                        
                        # Reset error count on successful update
                        if error_count > 0:
                            logger.info(f"Progress update succeeded after {error_count} previous errors")
                            error_count = 0
                            
                    except Exception as e:
                        error_count += 1
                        logger.error(f"Error updating placement progress ({error_count}): {str(e)}")
                        
                        # Run diagnostics after errors
                        logger.info(f"Running diagnostics on placement task key {task_key} after error")
                        await diagnose_redis_key(redis, task_key)
                        
                        # Add longer delay after errors to avoid log spam
                        backoff_time = min(10 * error_count, 60)
                        logger.info(f"Backing off for {backoff_time} seconds before retrying")
                        await asyncio.sleep(backoff_time)
            
            # Start progress tracking
            progress_task = asyncio.create_task(update_progress())
            
            # Execute the placement analysis with timeout
            result = await asyncio.wait_for(
                analyze_and_create_keyword_placements(new_ctx, brief_id, force=force),
                timeout=WAIT_TIMEOUT
            )
            
            # Stop progress tracking
            progress_task.cancel()
            try:
                await progress_task
            except asyncio.CancelledError:
                pass
            
            # Update final status
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="completed",
                progress=100,
                task_name="keyword_placement",
                result=result
            )
            
            # Parse success/failure from result message
            status = "completed"
            message = str(result)
            if "error" in message.lower() or "failed" in message.lower():
                status = "completed_with_warnings"
            
            # Update brief metadata with placement results
            async with optimized_transaction_pattern() as session:
                # Query in a short transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if not brief:
                        logger.error(f"Brief {brief_id} not found")
                        return {"status": "error", "message": f"Brief {brief_id} not found"}
                
                # Prepare metadata
                existing_metadata = {}
                if brief.brief_metadata:
                    if isinstance(brief.brief_metadata, dict):
                        existing_metadata = brief.brief_metadata
                    elif isinstance(brief.brief_metadata, str):
                        try:
                            existing_metadata = json.loads(brief.brief_metadata)
                        except json.JSONDecodeError:
                            logger.error(f"Failed to parse brief_metadata as JSON: {brief.brief_metadata}")
                    else:
                        logger.error(f"Unexpected brief_metadata type: {type(brief.brief_metadata)}")
                
                metadata = {
                    **existing_metadata,
                    "keyword_placement_completed_at": datetime.now(UTC).isoformat(),
                    "keyword_placement_status": status,
                    "keyword_placement_message": message
                }
                
                # Update with a new transaction
                async with session.begin():
                    brief = await session.get(Brief, brief_id)
                    if brief:
                        brief.brief_metadata = metadata
            
            return {"status": status, "message": message, "brief_id": brief_id}
            
        except asyncio.TimeoutError:
            logger.warning(f"Timeout executing keyword placement for brief {brief_id}")
            
            # Run diagnostics on the task key to help debug timeouts
            logger.info(f"Running diagnostics on task key {task_key} after timeout")
            await diagnose_redis_key(redis, task_key)
            
            # Update task status with timeout error
            await update_task_status(
                redis=redis,
                task_key=task_key,
                status="timeout",
                progress=50,
                task_name="keyword_placement",
                error=f"Placement analysis timed out after {WAIT_TIMEOUT}s"
            )
            
            return {"status": "timeout", "message": f"Keyword placement timed out after {WAIT_TIMEOUT}s", "brief_id": brief_id}
        
    except Exception as e:
        logger.error(f"Error processing keyword placement for brief {brief_id}: {str(e)}")
        
        # Add stack trace for better debugging
        import traceback
        logger.error(f"Stack trace: {traceback.format_exc()}")
        
        # Run diagnostics on the task key to help debug exceptions
        logger.info(f"Running diagnostics on task key {task_key} after exception")
        await diagnose_redis_key(redis, task_key)
        
        # Update failure status using helper
        await update_task_status(
            redis=redis,
            task_key=task_key,
            status="failed",
            progress=0,
            task_name="keyword_placement",
            error=str(e)
        )
        
        return {"status": "error", "message": str(e), "brief_id": brief_id}
