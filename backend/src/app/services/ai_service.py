"""AI service for handling OpenAI interactions."""
import logging
from typing import Optional, Dict, Any, List
import json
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
    keywords: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = None

class AIService:
    """Service for handling AI operations using OpenAI."""

    def __init__(self, api_key: str = settings.OPENAI_API_KEY, mock: bool = settings.MOCK_API, worker_ctx: Optional[Dict[str, Any]] = None):
        """Initialize the service.
        
        Args:
            api_key: OpenAI API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.mock = mock
        self.worker_ctx = worker_ctx
        self.api_key = api_key
        self._client = None
        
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
            {
                "keyword": "mock keyword 1",
                "relevance_score": 0.95,
                "frequency": 3,
                "context": "Found in headings and body"
            },
            {
                "keyword": "mock keyword 2",
                "relevance_score": 0.85,
                "frequency": 2,
                "context": "Found in body text"
            }
        ]
        
        if request.focus_keyword:
            mock_keywords.append({
                "keyword": request.focus_keyword,
                "relevance_score": 1.0,
                "frequency": 5,
                "context": "Primary focus keyword"
            })
        
        return KeywordExtractionResponse(keywords=mock_keywords)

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
            system_prompt = f"""You are an expert SEO analyst. Your task is to extract relevant keywords from content and return them in a specific JSON format.
            Focus on terms that are:
            1. Semantically relevant to the topic
            2. Have good search potential
            3. Are contextually appropriate
            
            If a focus keyword is provided, ensure it and its variations are included.
            The content is in {request.language} language.
            
            IMPORTANT: Your response must be a valid JSON array containing objects with these exact keys:
            - keyword (string)
            - relevance_score (float between 0 and 1)
            - frequency (integer)
            - context (string)
            """
            
            user_prompt = f"""Extract up to {request.max_keywords} keywords from this content:

            {request.content}
            
            Focus keyword (if any): {request.focus_keyword if request.focus_keyword else 'None'}
            
            Return ONLY a JSON array in this exact format (no other text):
            [
                {{
                    "keyword": "example keyword",
                    "relevance_score": 0.95,
                    "frequency": 3,
                    "context": "Found in title and body"
                }}
            ]"""
            
            # Make API call using the official client
            try:
                completion = await self.client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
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
                content = completion.choices[0].message.content
                # Handle potential JSON string within the content
                if content.startswith('```json'):
                    content = content.split('```json')[1].split('```')[0].strip()
                elif content.startswith('[') and content.endswith(']'):
                    content = content.strip()
                keywords_json = json.loads(content)
                if not isinstance(keywords_json, list):
                    # If we got a JSON object with a keywords array
                    keywords_json = keywords_json.get('keywords', [])
                return KeywordExtractionResponse(keywords=keywords_json)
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
            
    async def close(self):
        """Close the OpenAI client."""
        # OpenAI client doesn't need explicit cleanup
        self._client = None