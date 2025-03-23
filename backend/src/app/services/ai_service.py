"""AI service for handling OpenAI interactions."""
from loguru import logger
from typing import Optional, Dict, Any, List
import json
import numpy as np
from numpy._core.defchararray import str_len
from openai import OpenAI, AsyncOpenAI
from pydantic import BaseModel, Field
from arq.worker import Retry

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker


# Constants
OPENAI_API_URL = "https://api.openai.com/v1"
HTTP_TIMEOUT = 60.0  # 60 seconds for LLM calls
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

class KeywordExtractionRequest(BaseModel):
    """Request model for keyword extraction."""
    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)
    max_keywords: int = Field(default=10, ge=1, le=50)
    focus_keyword: Optional[str] = None

class KeywordExtractionResponse(BaseModel):
    """Response model for keyword extraction."""
    keywords: List[str] = Field(default_factory=list)
    error: Optional[str] = None

class KeywordGenerationRequest(BaseModel):
    """Request model for keyword generation."""
    seed_keyword: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)
    keyword_intent: str = Field(..., min_length=1, max_length=3)

class KeywordGenerationResponse(BaseModel):
    """Response model for keyword generation."""
    keywords: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = None

class KeywordEmbeddingRequest(BaseModel):
    """Request model for keyword embedding."""
    keywords: List[str] = Field(..., min_length=1)
    focus_keyword: str = Field(..., min_length=1)

class KeywordEmbeddingResponse(BaseModel):
    """Response model for keyword embedding."""
    similarity_scores: List[float] = Field(default_factory=list)
    error: Optional[str] = None

class KeywordIntentRequest(BaseModel):
    """Request model for keyword intent."""
    keywords: List[str] = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)

class KeywordIntentResponse(BaseModel):
    """Response model for keyword intent."""
    intents: List[str] = Field(default_factory=list)
    error: Optional[str] = None

class ContentAnalysisRequest(BaseModel):
    """Request model for content analysis."""
    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)

class ContentAnalysisResponse(BaseModel):
    """Response model for content analysis."""
    analysis: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None

class CompetitorInsightRequest(BaseModel):
    """Request model for competitor insights."""
    url: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)

class TrackedPageInsightRequest(BaseModel):
    """Request model for tracked page insights."""
    url: str = Field(..., min_length=1)
    title: Optional[str] = None
    description: Optional[str] = None
    content: str = Field(..., min_length=1)
    tech_data: Dict[str, Any] = Field(default_factory=dict)
    language: str = Field(..., min_length=2, max_length=5)

class PerformanceMetricsInsightRequest(BaseModel):
    """Request model for performance metrics insights."""
    url: str = Field(..., min_length=1)
    time_period: str = Field(..., min_length=1)
    impressions: int = Field(...)
    clicks: int = Field(...)
    ctr: float = Field(...)
    position: float = Field(...)
    additional_metrics: Dict[str, Any] = Field(default_factory=dict)
    language: str = Field(..., min_length=2, max_length=5)

class AIInsightResponse(BaseModel):
    """Response model for AI insights."""
    insights: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None

class AIService:
    """Service for handling AI operations using OpenAI."""

    def __init__(self, api_key: str = settings.OPENAI_API_KEY, mock: bool = settings.MOCK_API, worker_ctx: Optional[Dict[str, Any]] = None, prompt_file: str = settings.PROMPT_FILE):
        """Initialize the service.
        
        Args:
            api_key: OpenAI API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
            prompt_file: Path to the prompt file
        """
        self.mock = mock
        self.worker_ctx = worker_ctx
        self.api_key = api_key
        self._client = None
        
        # Create circuit breakers with different timeouts for different operations
        self.circuit_breaker = CircuitBreaker(
            name="openai-api", 
            timeout=settings.CIRCUIT_BREAKER_TIMEOUT,
            failure_threshold=5,
            recovery_timeout=30
        )
        
        # Create a separate circuit breaker with longer timeout for content extraction
        self.extraction_circuit = CircuitBreaker(
            name="openai-extraction", 
            timeout=settings.OPENAI_TIMEOUT,  # Use the longer timeout from settings
            failure_threshold=3,  # More lenient threshold for long-running operations
            recovery_timeout=60,  # Longer recovery time
            reset_timeout=120  # Longer reset time for failure count
        )
        
        with open(prompt_file, "r") as f:
            self.prompts = json.load(f)["prompts"]
    @property
    def client(self) -> AsyncOpenAI:
        """Lazy initialization of OpenAI client."""
        if self._client is None and not self.mock:
            self._client = AsyncOpenAI(
                api_key=self.api_key,
                timeout=HTTP_TIMEOUT
            )
        return self._client

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
        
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
            mock_keywords.append(
                request.focus_keyword,
            )
        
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
        return KeywordEmbeddingResponse(similarity_scores=np.random.uniform(0, 1, len(request.keywords)).tolist())

    async def generate_keywords_from_seed(self, request: KeywordGenerationRequest) -> KeywordGenerationResponse:
        """Generate keywords from a seed keyword.
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}generating keywords from seed: {request.seed_keyword}")
            
            if self.mock:
                return self._get_mock_generation(request)

            prompt1 = "\n".join(self.prompts["seeded_generation_with_intent_alignment"]).format(
                Keyword=request.seed_keyword,
                Intent=request.keyword_intent,
                Language=request.language
            )
            prompt2 = "\n".join(self.prompts["seeded_generation_without_intent_alignment"]).format(
                Keyword=request.seed_keyword,
                Language=request.language
            )
            outputs = []
            for prompt in [prompt1, prompt2]:
                # Make API call using the official client
                try:
                    completion = await self.circuit_breaker.execute(
                        self.client.chat.completions.create,
                        model=settings.OPENAI_MODEL,
                        messages=[
                            {"role": "system", "content": prompt},
                        ],
                        temperature=1  # Lower temperature for more focused results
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
            return KeywordExtractionResponse(keywords=[], error=error_msg)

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
            
            prompt = "\n".join(self.prompts["get_keyword_intents"]).format(
                Language=request.language,
                Keywords="\n".join(request.keywords)
            )            
            # Make API call
            try:
                response = await self.circuit_breaker.execute(
                    self.client.chat.completions.create,
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": prompt},
                    ],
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
            
            # Content size-based timeout adjustment
            content_size = len(request.content)
            # Log the content size for monitoring
            logger.info(f"Content size for keyword extraction: {content_size} characters")
            
            # Make API call using the content extraction circuit breaker for better timeout handling
            try:
                # Use the extraction-specific circuit breaker with longer timeout
                completion = await self.extraction_circuit.execute(
                    self.client.chat.completions.create,
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,  # Lower temperature for more focused results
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

    async def get_keyword_embeddings(self, request: KeywordEmbeddingRequest, batch_size: int = 500) -> KeywordEmbeddingResponse:
        if self.mock:
            return self._get_mock_embeddings(request)
        try:
            # Get embedding for focus keyword
            try:
                response = await self.circuit_breaker.execute(
                    self.client.embeddings.create,
                    input=request.focus_keyword, 
                    model=settings.OPENAI_EMBEDDING_MODEL,
                    timeout=60.0  # Increase timeout for embedding requests
                )
                focus_keyword_embedding = response.data[0].embedding
            except Exception as e:
                error_str = str(e).lower()
                if any(term in error_str for term in ["timeout", "rate limit", "quota", "capacity"]):
                    logger.warning(f"Retryable error in focus keyword embedding: {error_str}")
                    raise Retry(defer=RETRY_DELAY * 2)
                raise
                
            # Process keyword batches
            similarity_scores = []
            for i in range(0, len(request.keywords), batch_size):
                batch = request.keywords[i:i + batch_size]
                try:
                    response = await self.circuit_breaker.execute(
                        self.client.embeddings.create,
                        input=batch, 
                        model=settings.OPENAI_EMBEDDING_MODEL,
                        timeout=60.0  # Increase timeout for batched requests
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
        
    async def close(self):
        """Close the OpenAI client."""
        # OpenAI client doesn't need explicit cleanup
        self._client = None

    async def generate_competitor_insights(self, request: CompetitorInsightRequest) -> AIInsightResponse:
        """Generate AI insights for a competitor page.
        
        Args:
            request: Competitor insight request
            
        Returns:
            AIInsightResponse with insights or error
            
        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}generating competitor insights for {request.url}")
            
            if self.mock:
                return AIInsightResponse(insights={
                    "language": request.language,
                    "summary": "This is a mock competitor insight. The competitor's website has good structure but lacks depth in content.",
                    "analysis": {
                        "strengths": ["Good navigation", "Fast loading", "Mobile friendly"],
                        "weaknesses": ["Thin content", "Limited keyword targeting", "Few backlinks"],
                        "content_quality": "Content is well-structured but lacks depth and expertise.",
                        "seo_elements": "Basic SEO elements implemented but missing schema markup and advanced optimizations.",
                        "recommendations": ["Create more in-depth content", "Add schema markup", "Improve internal linking"]
                    }
                })
            
            # Legacy prompt format for competitor insights
            legacy_prompt = f"""You will be given the content of a webpage within the <content> xml
                tag. Analyze this content as an SEO expert and provide insights in {request.language} language in markdown format. 
                
                IMPORTANT: You MUST write your entire response ONLY in {request.language} language. This includes ALL:
                - Section headers
                - Bullet points
                - Content analysis
                
                Do NOT use English unless {request.language} is English.
                
                Use the following structure:
                - Main headers should NOT have bullet points and should be followed by a colon
                - All content under headers should be bullet points at the inner level
                
                Focus on these sections (translate these section names to {request.language}):
                1. Content Quality and Structure
                2. SEO Elements Analysis
                3. Competitive Advantages and Weaknesses
                
                Take the domain {request.domain} into consideration in your analysis.

                <content>

                {request.content}

                </content>'
                    """
            
            try:
                response = await self.circuit_breaker.execute(
                    self.client.chat.completions.create,
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )
                
                content = response.choices[0].message.content.strip()
                
                # Format into our insight structure but keep the original output
                insights = {
                    "language": request.language,
                    "summary": content,
                    "legacy_format": True
                }
                
                # Log the insights generation
                logger.info(f"Generated competitor insights for {request.domain} in {request.language} language")
                
                return AIInsightResponse(insights=insights)
            except Exception as e:
                if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                    logger.warning(f"Rate limit or quota error: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                raise
        except Retry:
            raise
        except Exception as e:
            logger.error(f"Error generating competitor insights: {str(e)}")
            return AIInsightResponse(error=f"Failed to generate insights: {str(e)}")

    async def generate_tracked_page_insights(self, request: TrackedPageInsightRequest) -> AIInsightResponse:
        """Generate AI insights for a tracked page.
        
        Args:
            request: Tracked page insight request
            
        Returns:
            AIInsightResponse with insights or error
            
        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}generating tracked page insights for {request.url}")
            
            if self.mock:
                return AIInsightResponse(insights={
                    "language": request.language,
                    "summary": "This is a mock tracked page insight. The page has good content but needs technical SEO improvements.",
                    "analysis": {
                        "technical_issues": ["Missing canonical tag", "Slow loading images", "Mobile rendering issues"],
                        "content_assessment": "Content is comprehensive and well-written, covering the topic adequately.",
                        "seo_elements": "Title and meta description are well-optimized, but heading structure needs improvement.",
                        "user_experience": "Page is easy to navigate but has some accessibility issues.",
                        "recommendations": ["Add canonical tag", "Optimize images", "Improve heading structure", "Enhance mobile experience"]
                    }
                })
            
            # Legacy prompt format for tracked page insights
            legacy_prompt = f"""Analyze the following webpage content as an SEO expert and provide technical insights in {request.language} language in markdown format.
                
                IMPORTANT: You MUST write your entire response ONLY in {request.language} language. This includes ALL:
                - Section headers
                - Bullet points
                - Content analysis
                
                Do NOT use English unless {request.language} is English.
                
                Focus on:
                1. Overall Content Quality
                2. Technical SEO Elements
                3. Main Strengths and Weaknesses
                
                Technical data about the page:
                {json.dumps(request.tech_data, indent=2)}
                
                URL: {request.url}
                Title: {request.title}
                Description: {request.description}
                
                <content>
                {request.content}
                </content>
                """
            
            try:
                response = await self.circuit_breaker.execute(
                    self.client.chat.completions.create,
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )
                
                content = response.choices[0].message.content.strip()
                
                # Format into our insight structure but keep the original output
                insights = {
                    "language": request.language,
                    "summary": content,
                    "legacy_format": True
                }
                
                return AIInsightResponse(insights=insights)
            except Exception as e:
                if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                    logger.warning(f"Rate limit or quota error: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                raise
        except Retry:
            raise
        except Exception as e:
            logger.error(f"Error generating tracked page insights: {str(e)}")
            return AIInsightResponse(error=f"Failed to generate insights: {str(e)}")

    async def generate_performance_metrics_insights(self, request: PerformanceMetricsInsightRequest) -> AIInsightResponse:
        """Generate AI insights for performance metrics.
        
        Args:
            request: Performance metrics insight request
            
        Returns:
            AIInsightResponse with insights or error
            
        Raises:
            Retry: When a retryable error occurs
        """
        try:
            logger.info(f"{'Mock ' if self.mock else ''}generating performance metrics insights for {request.url}")
            
            if self.mock:
                return AIInsightResponse(insights={
                    "language": request.language,
                    "summary": "This is a mock performance insight. The page has good impressions but low CTR, indicating title/meta description improvements needed.",
                    "analysis": {
                        "performance_assessment": "The page is receiving good visibility but underperforming in terms of click-through rate.",
                        "strengths": ["Good search visibility", "Ranking for relevant terms"],
                        "weaknesses": ["Low CTR compared to industry average", "Average position could be improved"],
                        "opportunities": ["Optimize meta titles for better CTR", "Target related keywords", "Improve content quality", "Add compelling CTAs"],
                        "recommendations": ["Revise title and meta description", "Improve content relevance to search intent", "Test different CTA formats"]
                    }
                })
            
            # Format performance data for the prompt
            performance_data = f"""
URL: {request.url}
Time period: {request.time_period}
Total Impressions: {request.impressions}
Total Clicks: {request.clicks}
Average CTR over the period: {(100*request.ctr):.2f}%
Average Position over the period: {request.position:.1f}
Additional metrics: {json.dumps(request.additional_metrics)}
"""
            
            # Legacy prompt format for performance metrics insights
            legacy_prompt = f"""Analyze the following performance data for a url on google search page. This page is not advertized, and the data is for organic ranking and impressions. Provide insights in {request.language} language in markdown format.
                
                IMPORTANT: You MUST write your entire response ONLY in {request.language} language. This includes ALL:
                - Section headers
                - Bullet points
                - Analysis
                
                Do NOT use English unless {request.language} is English.
                
                Focus on these sections (translate these section names to {request.language}):
                1. Key metrics and trends
                2. Performance issues and opportunities
                
                Avoid applying aggregate functions to the data such as summing up or averaging numbers. Either quote the existing numbers or speak in general and abstract terms like increase, decrease, minimum, maximum.

                Performance Data:
                {performance_data}
                """
            # Make API call
            try:
                response = await self.circuit_breaker.execute(
                    self.client.chat.completions.create,
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )
                
                content = response.choices[0].message.content.strip()
                
                # Format into our insight structure but keep the original output
                insights = {
                    "language": request.language,
                    "summary": content,
                    "legacy_format": True
                }
                
                return AIInsightResponse(insights=insights)
            except Exception as e:
                if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                    logger.warning(f"Rate limit or quota error: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                raise
                
        except Retry:
            raise
        except Exception as e:
            logger.error(f"Error generating performance metrics insights: {str(e)}")
            return AIInsightResponse(error=f"Failed to generate insights: {str(e)}")