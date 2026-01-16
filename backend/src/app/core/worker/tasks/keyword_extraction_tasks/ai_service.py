"""KeywordAIService - AI-powered keyword operations.

This module contains the KeywordAIService class for handling keyword-related
AI operations using OpenAI, including extraction, generation, intent classification,
and embeddings.
"""

import json
from collections.abc import MutableMapping
from json import JSONDecodeError
from typing import Any

import numpy as np
from arq.worker import Retry
from langfuse import observe
from loguru import logger

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.worker.constants import HTTP_TIMEOUT, RETRY_DELAY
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
        from src.app.services.ai_service import SingleKeywordIntentResponse

        mock_intents = [
            SingleKeywordIntentResponse(keyword=kw, intents=[1, 2])  # Mock: informational + commercial
            for kw in request.keywords
        ]
        return KeywordIntentResponse(intents=mock_intents)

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
