"""AI service for handling OpenAI interactions."""
import logging
from typing import Optional, Dict, Any, List
import json
import numpy as np
from numpy._core.defchararray import str_len
from openai import OpenAI, AsyncOpenAI
from pydantic import BaseModel, Field
from arq.worker import Retry

from src.app.core.config import settings

logger = logging.getLogger(__name__)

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
                    completion = await self.client.chat.completions.create(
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
            if "rate" in str(e).lower() or "timeout" in str(e).lower():
                raise Retry(defer=RETRY_DELAY)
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
            logger.info(f"{'Mock ' if self.mock else ''}getting keyword intents for keywords: {', '.join(request.keywords)}")
            
            if self.mock:
                return self._get_mock_intents(request)
            
            prompt = "\n".join(self.prompts["get_keyword_intents"]).format(
                Language=request.language,
                Keywords="\n".join(request.keywords)
            )            
            # Make API call
            try:
                response = await self.client.chat.completions.create(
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
                    
                4. Output Formatting:
                    - Each keyword or phrase (single or multiple words) should be returned on a single line without any other formatting.
                    - Do not include numbers, bullet points, or additional characters before the keywords.
                    - Return only keywords, nothing else."""
            
            # Make API call using the official client
            try:
                completion = await self.client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3  # Lower temperature for more focused results
                )
            except Exception as e:
                if "rate limit" in str(e).lower() or "quota" in str(e).lower():
                    logger.warning(f"Rate limit or quota error: {str(e)}")
                    raise Retry(defer=RETRY_DELAY)
                raise
                
            # Extract the JSON string from the response
            try:
                results = completion.choices[0].message.content
                keywords = [kw.strip().lower() for kw in results.split("\n")]
                return KeywordExtractionResponse(keywords=keywords)
            except (KeyError, json.JSONDecodeError) as e:
                logger.error(f"Error parsing OpenAI response: {str(e)}")
                return KeywordExtractionResponse(
                    keywords=[],
                    error=f"Failed to parse AI response: {str(e)}"
                )

        except Retry:
            raise
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)
            if "rate" in str(e).lower() or "timeout" in str(e).lower():
                raise Retry(defer=RETRY_DELAY)
            return KeywordExtractionResponse(keywords=[], error=error_msg)

    async def get_keyword_embeddings(self, request: KeywordEmbeddingRequest, batch_size: int = 500) -> KeywordEmbeddingResponse:
        if self.mock:
            return self._get_mock_embeddings(request)
        try:
            response = await self.client.embeddings.create(input=request.focus_keyword, model=settings.OPENAI_EMBEDDING_MODEL)
            focus_keyword_embedding = response.data[0].embedding
            similarity_scores = []
            for i in range(0, len(request.keywords), batch_size):
                batch = request.keywords[i:i + batch_size]
                response = await self.client.embeddings.create(input=batch, model=settings.OPENAI_EMBEDDING_MODEL)
                similarity_scores.extend([np.dot(r.embedding, focus_keyword_embedding) / 
                    np.linalg.norm(r.embedding) * np.linalg.norm(focus_keyword_embedding) for r in response.data]
                )
            return KeywordEmbeddingResponse(
                similarity_scores=similarity_scores,
                error=None
            )
        except Exception as e:
            error_msg = f"OpenAI API error: {str(e)}"
            logger.error(error_msg)
            if "rate" in str(e).lower() or "timeout" in str(e).lower():
                raise Retry(defer=RETRY_DELAY)
            return KeywordEmbeddingResponse(similarity_scores=[], error=error_msg)
        
    async def analyze_content(self, raw_html: str, markdown_content: str) -> ContentAnalysisResponse:
        return {
                    'structured_data': {
                        'schemas_found': [],
                        'by_type': {},
                        'counts': {
                            'json_ld': 0,
                            'microdata': 0,
                            'rdfa': 0,
                            'opengraph': 0
                        }
                    },
                    'content_elements': {
                        'faqs': {
                            'count': 0,
                            'items': [],
                            'has_schema_markup': False
                        },
                        'images': {
                            'count': 0,
                            'with_alt': 0,
                            'details': []
                        },
                        'tables': {
                            'count': 0,
                            'with_headers': 0,
                            'details': []
                        },
                        'links': {
                            'internal_count': 1,
                            'external_count': 1,
                            'internal_links': ['https://example.com'],
                            'external_links': ['https://test.com']
                        }
                    },
                    'seo_metrics': {
                        'text_html_ratio': 0.7,
                        'word_count': 50,
                        'heading_structure': {
                            'h1_count': 1,
                            'h2_count': 2,
                            'h3_count': 0,
                            'h4_count': 0,
                            'h5_count': 0,
                            'h6_count': 0
                        }
                    },
                    'performance_metrics': {
                        'load_time': None,
                        'page_size': 500,
                        'resource_counts': {
                            'scripts': 0,
                            'stylesheets': 0,
                            'images': 0,
                            'fonts': 0
                        }
                    }
                }    
    async def close(self):
        """Close the OpenAI client."""
        # OpenAI client doesn't need explicit cleanup
        self._client = None