"""AI service for handling OpenAI interactions."""

import json
from collections.abc import AsyncGenerator, Mapping
from types import TracebackType
from typing import Any, cast

from arq.worker import Retry
from langfuse import get_client as get_langfuse_client
from langfuse import observe
from loguru import logger
from openai import AsyncAzureOpenAI, AsyncOpenAI
from openai.types.chat.chat_completion import (
    ChatCompletion,
    ChatCompletionMessage,
    Choice,
    CompletionUsage,
)
from openai.types.create_embedding_response import CreateEmbeddingResponse
from openai.types.create_embedding_response import Usage as EmbeddingUsage
from openai.types.embedding import Embedding
from openai.types.responses import (
    ResponseStreamEvent,
)
from pydantic import BaseModel, Field

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker

# Constants
HTTP_TIMEOUT = 60.0  # 60 seconds for LLM calls
RETRY_DELAY = 5  # seconds

langfuse_client = get_langfuse_client()

class KeywordExtractionRequest(BaseModel):
    """Request model for keyword extraction."""

    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)
    max_keywords: int = Field(default=10, ge=1, le=50)
    focus_keyword: str | None = None


class KeywordExtractionResponse(BaseModel):
    """Response model for keyword extraction."""

    keywords: list[str] = Field(default_factory=list)
    error: str | None = None


class KeywordGenerationRequest(BaseModel):
    """Request model for keyword generation."""

    seed_keyword: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)
    keyword_intent: str = Field(..., min_length=1, max_length=3)


class KeywordGenerationResponse(BaseModel):
    """Response model for keyword generation."""

    keywords: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None


class KeywordEmbeddingRequest(BaseModel):
    """Request model for keyword embedding."""

    keywords: list[str] = Field(..., min_length=1)
    focus_keyword: str = Field(..., min_length=1)


class KeywordEmbeddingResponse(BaseModel):
    """Response model for keyword embedding."""

    similarity_scores: list[float] = Field(default_factory=list)
    error: str | None = None


class KeywordIntentRequest(BaseModel):
    """Request model for keyword intent."""

    keywords: list[str] = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)


class SingleKeywordIntentResponse(BaseModel):
    """Response model for single keyword intent."""

    keyword: str = Field(..., min_length=1)
    intents: list[int] = Field(..., min_length=0)


class KeywordIntentResponse(BaseModel):
    """Response model for keyword intent."""

    intents: list[SingleKeywordIntentResponse] = Field(default_factory=list)
    error: str | None = None


class ContentAnalysisRequest(BaseModel):
    """Request model for content analysis."""

    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)


class ContentAnalysisResponse(BaseModel):
    """Response model for content analysis."""

    analysis: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class CompetitorInsightRequest(BaseModel):
    """Request model for competitor insights."""

    url: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    language: str = Field(..., min_length=2, max_length=5)


class TrackedPageInsightRequest(BaseModel):
    """Request model for tracked page insights."""

    url: str = Field(..., min_length=1)
    title: str | None = None
    description: str | None = None
    content: str = Field(..., min_length=1)
    tech_data: dict[str, Any] = Field(default_factory=dict)
    language: str = Field(..., min_length=2, max_length=5)


class PerformanceMetricsInsightRequest(BaseModel):
    """Request model for performance metrics insights."""

    url: str = Field(..., min_length=1)
    time_period: str = Field(..., min_length=1)
    impressions: int = Field(...)
    clicks: int = Field(...)
    ctr: float = Field(...)
    position: float = Field(...)
    additional_metrics: dict[str, Any] = Field(default_factory=dict)
    language: str = Field(..., min_length=2, max_length=5)


class AIInsightResponse(BaseModel):
    """Response model for AI insights."""

    insights: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class AIService:
    """Service for handling raw OpenAI API calls."""

    def __init__(
        self,
        api_key: str = settings.OPENAI_API_KEY,
        mock: bool = settings.MOCK_API,
        worker_ctx: Mapping[str, Any] | None = None,
    ):
        """Initialize the service.

        Args:
            api_key: OpenAI API key
            mock: Whether to use mock data instead of real API calls
            worker_ctx: Optional ARQ worker context for resource sharing
        """
        self.mock = mock
        self.worker_ctx = worker_ctx
        self.api_key = api_key
        self._client: AsyncOpenAI | None = None

        # Create circuit breakers with different timeouts for different operations
        self.circuit_breaker = CircuitBreaker(
            name="openai-api", timeout=settings.CIRCUIT_BREAKER_TIMEOUT, failure_threshold=5, recovery_timeout=30
        )

        # Create a separate circuit breaker with longer timeout for content extraction
        self.extraction_circuit = CircuitBreaker(
            name="openai-extraction",
            timeout=settings.OPENAI_TIMEOUT,  # Use the longer timeout from settings
            failure_threshold=3,  # More lenient threshold for long-running operations
            recovery_timeout=60,  # Longer recovery time
            reset_timeout=120,  # Longer reset time for failure count
        )

    @property
    def client(self) -> AsyncOpenAI:
        """Lazy initialization of OpenAI client."""
        if self._client is None and not self.mock:
            if settings.OPENAI_API_TYPE == "azure":
                self._client = AsyncAzureOpenAI(
                    api_key=settings.AZURE_OPENAI_API_KEY,
                    azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
                    api_version=settings.AZURE_OPENAI_API_VERSION,
                    timeout=HTTP_TIMEOUT,
                )
            else:
                self._client = AsyncOpenAI(api_key=self.api_key, timeout=HTTP_TIMEOUT)
        assert self._client is not None
        return self._client

    async def __aenter__(self) -> "AIService":
        """Async context manager entry."""
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None:
        """Async context manager exit."""
        await self.close()

    @observe(name="ai_generate", as_type="generation")
    async def create_chat_completion(
        self,
        messages: list[dict[str, str]],
        model: str = settings.OPENAI_MODEL,
        temperature: float = 0.7,
        use_extraction_circuit: bool = False,
        max_tokens: int | None = None,
    ) -> "ChatCompletion":
        """Create a chat completion using OpenAI's API.

        Args:
            messages: List of message dictionaries with role and content
            model: OpenAI model to use
            temperature: Temperature for response generation
            use_extraction_circuit: Whether to use the extraction circuit breaker
            max_tokens: Maximum number of tokens to generate

        Returns:
            dict containing the API response

        Raises:
            Retry: When a retryable error occurs
        """
        if self.mock:
            return ChatCompletion(
                id="mock_response",
                object="chat.completion",
                created=1234567890,
                model=model,
                choices=[
                    Choice(
                        message=ChatCompletionMessage(role="assistant", content="Mock response"),
                        finish_reason="stop",
                        index=0,
                    )
                ],
                usage=CompletionUsage(prompt_tokens=5, completion_tokens=10, total_tokens=15),
            )

        try:
            circuit = self.extraction_circuit if use_extraction_circuit else self.circuit_breaker
            params = {"model": model, "messages": messages, "temperature": temperature}

            # Add max_tokens if specified
            if max_tokens is not None:
                params["max_tokens"] = max_tokens

            completion = await circuit.execute(self.client.chat.completions.create, **params)
            if completion.usage:
                langfuse_client.update_current_generation(
                    model=completion.model,
                    usage_details={
                        "input_tokens": completion.usage.prompt_tokens,
                        "output_tokens": completion.usage.completion_tokens,
                        "total_tokens": completion.usage.total_tokens,
                    },
                )
            return completion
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

    @observe(name="ai_stream", as_type="generation")
    async def create_response_stream(
        self,
        input: str,
        instructions: str | None = None,
        previous_response_id: str | None = None,
        model: str = settings.OPENAI_MODEL,
        temperature: float = 0.7,
        use_extraction_circuit: bool = False,
        max_tokens: int | None = None,
        stream: bool = False,
        store: bool = False,
    ) -> AsyncGenerator[ResponseStreamEvent]:
        """Create a response using OpenAI's API.

        Args:
            messages: List of message dictionaries with role and content
            model: OpenAI model to use
            temperature: Temperature for response generation
            use_extraction_circuit: Whether to use the extraction circuit breaker
            max_tokens: Maximum number of tokens to generate

        Returns:
            dict containing the API response

        Raises:
            Retry: When a retryable error occurs
        """
        try:
            circuit = (
                self.extraction_circuit
                if use_extraction_circuit
                else self.circuit_breaker
            )
            params = {
                "model": model,
                "input": input,
                "instructions": instructions,
                "previous_response_id": previous_response_id,
                "temperature": temperature,
                "stream": stream,
                "store": store,
            }

            # Add max_tokens if specified
            if max_tokens is not None:
                params["max_tokens"] = max_tokens

            response = cast(
                AsyncGenerator[ResponseStreamEvent],
                await circuit.execute(self.client.responses.create, **params),
            )
            return response
        except Exception as e:
            error_str = str(e).lower()

            # Enhanced logging for OpenAI errors
            logger.error(f"OpenAI API error details: {type(e).__name__}: {str(e)}")

            if not error_str or error_str.strip() == "":
                logger.warning(
                    "Empty error message from OpenAI API, treating as a service availability issue"
                )
                raise Retry(defer=RETRY_DELAY * 2)

            if "rate limit" in error_str or "quota" in error_str:
                logger.warning(f"Rate limit or quota error: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            elif "timeout" in error_str or "timed out" in error_str:
                logger.warning(
                    f"OpenAI API timeout error: {str(e)}. Retrying with exponential backoff."
                )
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

    @observe(name="ai_create_response", as_type="generation")
    async def create_response(
        self,
        system_prompt: str,
        model: str = settings.OPENAI_MODEL,
        temperature: float = 0.7,
        max_output_tokens: int = 4096,
        use_extraction_circuit: bool = False,
    ) -> ChatCompletion:
        """Create a response using OpenAI's API with extended token limits.

        Args:
            system_prompt: The system prompt content
            model: OpenAI model to use
            temperature: Temperature for response generation
            max_output_tokens: Maximum number of tokens to generate in the response
            use_extraction_circuit: Whether to use the extraction circuit breaker

        Returns:
            dict containing the API response

        Raises:
            Retry: When a retryable error occurs
        """
        if self.mock:
            return ChatCompletion(
                id="mock_response",
                object="chat.completion",
                created=1234567890,
                model=model,
                choices=[
                    Choice(
                        message=ChatCompletionMessage(role="assistant", content="Mock response"),
                        finish_reason="stop",
                        index=0,
                    )
                ],
                usage=CompletionUsage(prompt_tokens=5, completion_tokens=10, total_tokens=15),
            )

        try:
            logger.info(f"Using OpenAI API with model {model} and max_tokens={max_output_tokens}")

            circuit = self.extraction_circuit if use_extraction_circuit else self.circuit_breaker
            if "o3" in model or "o1" in model:
                response: ChatCompletion = await circuit.execute(
                    self.client.chat.completions.create,
                    model=model,
                    messages=[{"role": "system", "content": system_prompt}],
                    reasoning_effort="low",
                )
            else:
                response = await circuit.execute(
                    self.client.chat.completions.create,
                    model=model,
                    messages=[{"role": "system", "content": system_prompt}],
                    temperature=temperature,
                    max_tokens=max_output_tokens,
                )
            if response.usage:
                langfuse_client.update_current_generation(
                    model=response.model,
                    usage_details={
                        "input_tokens": response.usage.prompt_tokens,
                        "output_tokens": response.usage.completion_tokens,
                        "total_tokens": response.usage.total_tokens,
                    },
                )
            return response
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

    @observe(name="ai_create_embeddings", as_type="embedding")
    async def create_embedding(
        self, input_text: str | list[str], model: str = settings.OPENAI_EMBEDDING_MODEL
    ) -> CreateEmbeddingResponse:
        """Create embeddings using OpenAI's API.

        Args:
            input_text: Text or list of texts to embed
            model: OpenAI model to use for embeddings

        Returns:
            dict containing the API response

        Raises:
            Retry: When a retryable error occurs
        """
        if self.mock:
            import numpy as np

            mock_embedding = np.random.uniform(-1, 1, 1536).tolist()  # OpenAI embeddings are 1536-dimensional
            return CreateEmbeddingResponse(
                data=[Embedding(index=0, embedding=mock_embedding, object="embedding")],
                model=model,
                object="list",
                usage=EmbeddingUsage(prompt_tokens=5, total_tokens=10),
            )

        try:
            response = await self.circuit_breaker.execute(
                self.client.embeddings.create,
                input=input_text,
                model=model,
                timeout=60.0,  # Increase timeout for embedding requests
            )
            langfuse_client.update_current_generation(
                model=response.model,
                usage_details={
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": 0,
                    "total_tokens": response.usage.total_tokens,
                }
            )
            return response
        except Exception as e:
            error_str = str(e).lower()
            if any(term in error_str for term in ["timeout", "rate limit", "quota", "capacity"]):
                logger.warning(f"Retryable error in embeddings: {error_str}")
                raise Retry(defer=RETRY_DELAY * 2)
            raise

    @observe(name="generate_competitor_insights", as_type="generation")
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
                return AIInsightResponse(
                    insights={
                        "language": request.language,
                        "summary": "This is a mock competitor insight. The competitor's website has good structure but lacks depth in content.",
                        "analysis": {
                            "strengths": ["Good navigation", "Fast loading", "Mobile friendly"],
                            "weaknesses": ["Thin content", "Limited keyword targeting", "Few backlinks"],
                            "content_quality": "Content is well-structured but lacks depth and expertise.",
                            "seo_elements": "Basic SEO elements implemented but missing schema markup and advanced optimizations.",
                            "recommendations": [
                                "Create more in-depth content",
                                "Add schema markup",
                                "Improve internal linking",
                            ],
                        },
                    }
                )

            # Legacy prompt format for competitor insights
            legacy_prompt = f"""You will be given the content of a webpage within the <content> xml
                tag. Analyze this content as an SEO expert and provide insights in {request.language} language in markdown format.

                IMPORTANT: You MUST write your entire response ONLY in {request.language} language. This includes ALL:
                - Section headers
                - Bullet points
                - Content analysis

                Do NOT use English unless {request.language} is English.

                Make it concise and to the point. Don't go above 300 words.

                Use the following structure:
                - Main headers should NOT have bullet points and should be followed by a colon
                - All content under headers should be bullet points at the inner level

                Focus on these sections (translate these section names to {request.language}):
                1. Content Quality and Structure
                2. Competitive Advantages and Weaknesses

                Take the domain {request.domain} into consideration in your analysis.

                <content>

                {request.content}

                </content>'
                    """

            try:
                response = await self.create_chat_completion(
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )

                content = (
                    response.choices[0].message.content.strip()
                    if response.choices[0].message.content
                    else ""
                )

                # Format into our insight structure but keep the original output
                insights = {"language": request.language, "summary": content, "legacy_format": True}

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

    @observe(name="generate_tracked_page_insights", as_type="generation")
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
                return AIInsightResponse(
                    insights={
                        "language": request.language,
                        "summary": "This is a mock tracked page insight. The page has good content but needs technical SEO improvements.",
                        "analysis": {
                            "technical_issues": [
                                "Missing canonical tag",
                                "Slow loading images",
                                "Mobile rendering issues",
                            ],
                            "content_assessment": "Content is comprehensive and well-written, covering the topic adequately.",
                            "seo_elements": "Title and meta description are well-optimized, but heading structure needs improvement.",
                            "user_experience": "Page is easy to navigate but has some accessibility issues.",
                            "recommendations": [
                                "Add canonical tag",
                                "Optimize images",
                                "Improve heading structure",
                                "Enhance mobile experience",
                            ],
                        },
                    }
                )

            # Legacy prompt format for tracked page insights
            legacy_prompt = f"""Analyze the following webpage content as an SEO expert and provide technical insights in {request.language} language in markdown format.

                IMPORTANT: You MUST write your entire response ONLY in {request.language} language. This includes ALL:
                - Section headers
                - Bullet points
                - Content analysis

                Do NOT use English unless {request.language} is English.

                Focus on:
                1. Overall Content Quality
                2. Main Strengths and Weaknesses

                Make it concise and to the point. Don't go above 300 words.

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
                response = await self.create_chat_completion(
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )

                content = (
                    response.choices[0].message.content.strip()
                    if response.choices[0].message.content
                    else ""
                )

                # Format into our insight structure but keep the original output
                insights = {"language": request.language, "summary": content, "legacy_format": True}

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

    @observe(name="generate_performance_metrics_insights", as_type="generation")
    async def generate_performance_metrics_insights(
        self, request: PerformanceMetricsInsightRequest
    ) -> AIInsightResponse:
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
                return AIInsightResponse(
                    insights={
                        "language": request.language,
                        "summary": "This is a mock performance insight. The page has good impressions but low CTR, indicating title/meta description improvements needed.",
                        "analysis": {
                            "performance_assessment": "The page is receiving good visibility but underperforming in terms of click-through rate.",
                            "strengths": ["Good search visibility", "Ranking for relevant terms"],
                            "weaknesses": [
                                "Low CTR compared to industry average",
                                "Average position could be improved",
                            ],
                            "opportunities": [
                                "Optimize meta titles for better CTR",
                                "Target related keywords",
                                "Improve content quality",
                                "Add compelling CTAs",
                            ],
                            "recommendations": [
                                "Revise title and meta description",
                                "Improve content relevance to search intent",
                                "Test different CTA formats",
                            ],
                        },
                    }
                )

            # Format performance data for the prompt
            performance_data = f"""
URL: {request.url}
Time period: {request.time_period}
Total Impressions: {request.impressions}
Total Clicks: {request.clicks}
Average CTR over the period: {(100 * request.ctr):.2f}%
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

                Make it concise and to the point. Don't go above 300 words.

                Avoid applying aggregate functions to the data such as summing up or averaging numbers. Either quote the existing numbers or speak in general and abstract terms like increase, decrease, minimum, maximum.

                Performance Data:
                {performance_data}
                """
            # Make API call
            try:
                response = await self.create_chat_completion(
                    messages=[
                        {"role": "system", "content": legacy_prompt},
                    ]
                )

                content = (
                    response.choices[0].message.content.strip()
                    if response.choices[0].message.content
                    else ""
                )

                # Format into our insight structure but keep the original output
                insights = {"language": request.language, "summary": content, "legacy_format": True}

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

    async def close(self) -> None:
        """Close the OpenAI client."""
        self._client = None
