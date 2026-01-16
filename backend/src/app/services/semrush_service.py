"""Service for handling Semrush API interactions."""

import asyncio
import csv
import io
import re
from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, TypedDict, cast
from urllib.parse import quote_plus

import httpx
from arq.worker import Retry
from loguru import logger
from pydantic import BaseModel, Field

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker

if TYPE_CHECKING:
    from src.app.models import BriefKeyword

# Constants
HTTP_TIMEOUT = 30.0  # seconds
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds


class SemrushKeywordRequest(BaseModel):
    keyword: str = Field(..., description="The search query")
    database: str = Field(..., description="The country code")
    keyword_count: int = Field(
        default=settings.SEMRUSH_RELATED_KEYWORD_COUNT, description="The number of keywords to retrieve"
    )

    def to_params(self) -> dict[str, Any]:
        return {
            "key": settings.SEMRUSH_API_KEY,
            "type": "phrase_related",
            "phrase": self.keyword,
            "database": self.database,
            "display_limit": self.keyword_count,
            "export_columns": "Ph,Nq,Kd,In",
        }


class SemrushKeywordDataRequest(BaseModel):
    keywords: list[str] = Field(..., description="List of keywords")
    database: str = Field(..., description="The language code")

    def to_params(self) -> dict[str, Any]:
        return {
            "type": "phrase_these",
            "key": settings.SEMRUSH_API_KEY,
            "phrase": ";".join(self.keywords),
            "database": self.database,
            "export_columns": "Ph,Nq,Kd,In",
        }


class SemrushKeywordResponse(BaseModel):
    data: list[dict[str, Any]] = Field(default_factory=list, description="The list of related keywords")
    error: str | None = Field(default=None, description="The error message, if any")


class SemrushService:
    """Service for handling Semrush API interactions."""

    def __init__(
        self,
        api_key: str = settings.SEMRUSH_API_KEY,
        mock: bool = False,
        worker_ctx: Mapping[str, Any] | None = None,
    ) -> None:
        self.mock = mock
        self.worker_ctx = worker_ctx
        self._client: httpx.AsyncClient | None = None
        # Initialize circuit breaker - FIXED: Always create a new instance if not provided
        self.circuit_breaker = cast(
            CircuitBreaker,
            (
                worker_ctx.get("semrush_circuit")
                if worker_ctx and "semrush_circuit" in worker_ctx
                else CircuitBreaker("semrush-api", failure_threshold=5, recovery_timeout=30, timeout=HTTP_TIMEOUT)
            ),
        )
        logger.info(f"Initialized SemrushService with circuit breaker: {self.circuit_breaker!r}")

    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=HTTP_TIMEOUT, limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
            )
        return self._client

    async def get_related_keywords(self, request: SemrushKeywordRequest) -> SemrushKeywordResponse:
        """Get keywords for a query with circuit breaker protection."""
        try:
            logger.info(f"{'Mock ' if self.mock else ''}getting keywords for query: {request!r}")

            if self.mock:
                return self._get_mock_keywords(request)

            # Make API call with circuit breaker
            try:
                params = request.to_params()
                logger.info(f"{'Mock ' if self.mock else ''}params: {params!r}")

                # Wrap the API call with circuit breaker
                response = await self.circuit_breaker.execute(self.client.get, settings.SEMRUSH_API_URL, params=params)
                response.raise_for_status()

            except httpx.TimeoutException as e:
                logger.warning(f"SemrushAPI timeout: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            except httpx.RequestError as e:
                logger.warning(f"SemrushAPI request error: {str(e)}")
                raise Retry(defer=RETRY_DELAY)

            results = []
            csv_data = response.text
            logger.debug(f"CSV data: {len(csv_data.split('\n'))} lines")
            reader = csv.DictReader(io.StringIO(csv_data), delimiter=";")
            for row in reader:
                row_values = list(row.values())

                # Handle potential None or empty values safely
                keyword = row_values[0].lower().strip() if len(row_values) > 0 and row_values[0] else ""

                # Safe conversion for volume
                try:
                    volume = int(row_values[1]) if len(row_values) > 1 and row_values[1] else 0
                except (ValueError, TypeError):
                    volume = 0

                # Safe conversion for KD
                try:
                    kd = int(row_values[2]) if len(row_values) > 2 and row_values[2] else 0
                except (ValueError, TypeError):
                    kd = 0

                # Safe handling for intents
                intents = (
                    row_values[3].replace(",", "").replace(" ", "") if len(row_values) > 3 and row_values[3] else ""
                )

                results.append({"keyword": keyword, "volume": volume, "kd": kd, "intents": intents})

            if not results:
                return SemrushKeywordResponse(data=[], error="Failed to get keyword data")
            return SemrushKeywordResponse(data=results, error=None)
        except Exception as e:
            error_msg = f"SemrushAPI error: {str(e)}"
            logger.error(error_msg)
            error_str = str(e).lower()
            if "quota" in error_str or "rate limit" in error_str:
                raise Retry(defer=RETRY_DELAY)
            if "timeout" in error_str:
                raise Retry(defer=RETRY_DELAY * 2)  # Longer delay for timeouts
            return SemrushKeywordResponse(data=[], error=error_msg)

    async def get_related_questions(self, request: SemrushKeywordRequest) -> SemrushKeywordResponse:
        """Get keywords for a query with circuit breaker protection."""
        try:
            logger.info(f"{'Mock ' if self.mock else ''}getting keywords for query: {request!r}")

            if self.mock:
                return self._get_mock_keywords(request)

            # Make API call with circuit breaker
            try:
                params = request.to_params()
                params["type"] = "phrase_questions"
                logger.info(f"{'Mock ' if self.mock else ''}params: {params!r}")

                # Wrap the API call with circuit breaker
                response = await self.circuit_breaker.execute(self.client.get, settings.SEMRUSH_API_URL, params=params)
                response.raise_for_status()

            except httpx.TimeoutException as e:
                logger.warning(f"SemrushAPI timeout: {str(e)}")
                raise Retry(defer=RETRY_DELAY)
            except httpx.RequestError as e:
                logger.warning(f"SemrushAPI request error: {str(e)}")
                raise Retry(defer=RETRY_DELAY)

            results = []
            csv_data = response.text
            logger.debug(f"CSV data: {len(csv_data.split('\n'))} lines")
            reader = csv.DictReader(io.StringIO(csv_data), delimiter=";")
            for row in reader:
                row_values = list(row.values())

                # Handle potential None or empty values safely
                keyword = row_values[0].lower().strip() if len(row_values) > 0 and row_values[0] else ""

                # Safe conversion for volume
                try:
                    volume = int(row_values[1]) if len(row_values) > 1 and row_values[1] else 0
                except (ValueError, TypeError):
                    volume = 0

                # Safe conversion for KD
                try:
                    kd = int(row_values[2]) if len(row_values) > 2 and row_values[2] else 0
                except (ValueError, TypeError):
                    kd = 0

                # Safe handling for intents
                intents = (
                    row_values[3].replace(",", "").replace(" ", "") if len(row_values) > 3 and row_values[3] else ""
                )

                results.append({"keyword": keyword, "volume": volume, "kd": kd, "intents": intents})

            if not results:
                return SemrushKeywordResponse(data=[], error="Failed to get keyword data")
            return SemrushKeywordResponse(data=results, error=None)
        except Exception as e:
            error_msg = f"SemrushAPI error: {str(e)}"
            logger.error(error_msg)
            error_str = str(e).lower()
            if "quota" in error_str or "rate limit" in error_str:
                raise Retry(defer=RETRY_DELAY)
            if "timeout" in error_str:
                raise Retry(defer=RETRY_DELAY * 2)  # Longer delay for timeouts
            return SemrushKeywordResponse(data=[], error=error_msg)

    def _get_mock_keywords(self, request: SemrushKeywordRequest) -> SemrushKeywordResponse:
        if isinstance(request.keyword, str):
            return SemrushKeywordResponse(
                data=[{"keyword": request.keyword, "volume": 100, "kd": 10, "intents": "01"}], error=None
            )
        return SemrushKeywordResponse(
            data=[{"keyword": keyword, "volume": 100, "kd": 10, "intents": "01"} for keyword in request.keyword],
            error=None,
        )

    async def get_keyword_data(
        self, request: SemrushKeywordDataRequest, batch_size: int = settings.SEMRUSH_DATA_BATCH_SIZE
    ) -> SemrushKeywordResponse:
        """Get keyword data with circuit breaker protection."""
        if self.mock:
            return self._get_mock_keyword_data(request)

        results = []
        errors = []

        batches = build_keyword_batches(request.keywords, batch_size, 3500)

        for batch_index, batch in enumerate(batches):
            try:
                params = request.to_params()
                params["phrase"] = ";".join(batch)

                # Log params with proper formatting
                # logger.info(f"Batch {i//batch_size + 1} params: {params!r}")

                # Wrap the API call with circuit breaker
                try:
                    response = await self.circuit_breaker.execute(
                        self.client.get, settings.SEMRUSH_API_URL, params=params, follow_redirects=True
                    )
                    response.raise_for_status()
                except Exception as e:
                    error_str = str(e).lower()
                    if "timeout" in error_str or "rate limit" in error_str or "quota" in error_str:
                        logger.warning(f"Temporary error processing batch: {error_str}")
                        raise Retry(defer=RETRY_DELAY)
                    raise

                # Process CSV data from SEMrush
                csv_data = response.text

                # Log a sample of the response for debugging
                # logger.debug(f"CSV response first 100 chars: {csv_data[:100] if len(csv_data) > 0 else 'empty'}")

                # Improved error handling for CSV response
                if not csv_data or csv_data.strip() == "":
                    logger.warning("Empty CSV response from SEMrush API")
                    errors.append("Empty response from API")
                    continue

                # Check for API error messages in the response
                if re.search(r"ERROR \d{2,5} ::", csv_data):
                    error_message = csv_data.strip()
                    logger.warning(f"SEMrush API returned error: {error_message}")
                    errors.append(error_message)

                    # Add delay for API errors before continuing
                    await asyncio.sleep(2)
                    continue

                # Safely parse CSV
                try:
                    reader = csv.DictReader(io.StringIO(csv_data), delimiter=";")
                    row_count = 0

                    for row in reader:
                        row_count += 1
                        row_values = list(row.values())

                        # Handle potential None or empty values safely
                        keyword = row_values[0] if len(row_values) > 0 else ""

                        # Safe conversion for volume
                        try:
                            volume = (
                                int(row_values[1])
                                if len(row_values) > 1 and row_values[1]
                                else None
                            )
                        except (ValueError, TypeError):
                            volume = None

                        # Safe conversion for KD
                        try:
                            kd = (
                                int(row_values[2])
                                if len(row_values) > 2 and row_values[2]
                                else None
                            )
                            if kd == 0:
                                kd = None
                        except (ValueError, TypeError):
                            kd = None

                        # Safe handling for intents
                        intents = (
                            row_values[3].replace(",", "").replace(" ", "")
                            if len(row_values) > 3 and row_values[3]
                            else ""
                        )

                        results.append({"keyword": keyword, "volume": volume, "kd": kd, "intents": intents})

                    # Log number of rows processed
                    logger.info(f"Processed {row_count} rows from SEMrush CSV")

                    # Handle case where CSV was valid but no data rows were found
                    if row_count == 0:
                        logger.warning("CSV had headers but no data rows")
                        errors.append("CSV had no data rows")

                except csv.Error as csv_error:
                    error_msg = f"CSV parsing error: {str(csv_error)}"
                    logger.error(error_msg)
                    errors.append(error_msg)
                    continue

                # Add delay between batches to avoid rate limits
                if batch_index + 1 < len(batches):
                    logger.info("Adding delay between batches")
                    await asyncio.sleep(1)

                # Extra handling for small batches (which seem more prone to failure)
                if len(batch) < 10:
                    logger.info(f"Small batch of {len(batch)} keywords detected, adding extra delay")
                    await asyncio.sleep(1)  # Additional delay for small batches

            except httpx.HTTPStatusError as e:
                logger.error(f"HTTP error occurred: {e}")
                errors.append(str(e))
                continue
            except Exception as e:
                logger.error(f"Error processing batch: {e}")
                errors.append(str(e))
                continue

        if not results:
            error_msg = "Failed to get any keyword data"
            if errors:
                if all(err.endswith("NOTHING FOUND") for err in errors):
                    return SemrushKeywordResponse(
                        data=[
                            {
                                "keyword": keyword,
                                "volume": None,
                                "kd": None,
                                "intents": None,
                            }
                            for keyword in request.keywords
                        ],
                        error=None,
                    )
                error_msg += f": {'; '.join(errors[:3])}"  # Include first 3 errors only to avoid massive log entries
                if len(errors) > 3:
                    error_msg += f" (and {len(errors) - 3} more errors)"

            logger.error(f"SEMrush API failed to return any results: {error_msg}")
            return SemrushKeywordResponse(data=[], error=error_msg)

        # Some results but with errors
        if errors:
            error_msg = f"Partial success with {len(errors)} errors"
            logger.warning(f"SEMrush API returned {len(results)} results but with errors: {'; '.join(errors[:2])}")

        logger.info(f"SEMrush API returned {len(results)} keyword results successfully")
        return SemrushKeywordResponse(data=results, error=None if not errors else error_msg)

    def _get_mock_keyword_data(
        self, request: SemrushKeywordDataRequest, batch_size: int = 100
    ) -> SemrushKeywordResponse:
        return SemrushKeywordResponse(
            data=[{"keyword": keyword, "volume": 100, "kd": 10, "intents": "01"} for keyword in request.keywords],
            error=None,
        )


def build_keyword_batches(
    keywords: list[str],
    max_batch_size: int,
    max_encoded_len: int = 3500,
) -> list[list[str]]:
    """
    Split keywords into batches obeying:
    - max_batch_size (hard cap on keyword count)
    - max_encoded_len (hard cap on encoded phrase length)
    """
    batches: list[list[str]] = []
    current: list[str] = []

    for kw in keywords:
        tentative = current + [kw]

        # 1) Enforce keyword-count cap
        if len(tentative) > max_batch_size:
            if current:
                batches.append(current)
            current = [kw]
            continue

        # 2) Enforce encoded-length cap on phrase="k1;k2;..."
        phrase = ";".join(tentative)
        encoded_len = len(quote_plus(phrase))

        if encoded_len > max_encoded_len:
            if not current:
                # Edge case: even a single keyword would exceed the limit.
                # You can decide to still send it, or log/skip.
                batches.append([kw])
                current = []
            else:
                batches.append(current)
                current = [kw]
        else:
            current = tentative

    if current:
        batches.append(current)

    return batches


class KeywordMappingEntry(TypedDict):
    brief_keyword_id: int
    keyword_id: int


class KeywordMapping(TypedDict):
    keywords: list[str]
    mapping: dict[str, list[KeywordMappingEntry]]


def build_keyword_id_batches_with_mapping(
    keywords_to_process: Sequence[tuple["BriefKeyword", str]],
    max_batch_size: int,
    max_encoded_len: int = 3500,
) -> list[KeywordMapping]:
    """
    Build batches of:
        {
            "keywords": [str, ...],
            "mapping": {
                keyword_text: [
                    {"brief_keyword_id": int, "keyword_id": int},
                    ...
                ]
            }
        }

    while enforcing:
    - max_batch_size: max number of keywords per batch
    - max_encoded_len: max URL-encoded length of phrase="k1;k2;..."
    """
    batches: list[KeywordMapping] = []
    current_keywords: list[str] = []
    current_mapping: dict[str, list[KeywordMappingEntry]] = {}

    def encoded_len_for(batch_keywords: Iterable[str]) -> int:
        phrase = ";".join(batch_keywords)
        return len(quote_plus(phrase))

    for brief_keyword, keyword_text in keywords_to_process:
        tentative_keywords = current_keywords + [keyword_text]

        # 1) Enforce batch size cap
        if len(tentative_keywords) > max_batch_size:
            if current_keywords:
                batches.append(
                    {
                        "keywords": current_keywords,
                        "mapping": current_mapping,
                    }
                )
            current_keywords = [keyword_text]
            current_mapping = {
                keyword_text: [
                    {
                        "brief_keyword_id": brief_keyword.id,
                        "keyword_id": brief_keyword.keyword_id,
                    }
                ]
            }
            continue

        # 2) Enforce encoded phrase length cap
        tentative_encoded_len = encoded_len_for(tentative_keywords)

        if tentative_encoded_len > max_encoded_len:
            if not current_keywords:
                # Single keyword already too large, still emit it as its own batch
                batches.append(
                    {
                        "keywords": [keyword_text],
                        "mapping": {
                            keyword_text: [
                                {
                                    "brief_keyword_id": brief_keyword.id,
                                    "keyword_id": brief_keyword.keyword_id,
                                }
                            ]
                        },
                    }
                )
                current_keywords = []
                current_mapping = {}
            else:
                # Close current batch, start new with this keyword
                batches.append(
                    {
                        "keywords": current_keywords,
                        "mapping": current_mapping,
                    }
                )
                current_keywords = [keyword_text]
                current_mapping = {
                    keyword_text: [
                        {
                            "brief_keyword_id": brief_keyword.id,
                            "keyword_id": brief_keyword.keyword_id,
                        }
                    ]
                }
        else:
            # Safe to add to current batch
            current_keywords = tentative_keywords
            entry: KeywordMappingEntry = {
                "brief_keyword_id": brief_keyword.id,
                "keyword_id": brief_keyword.keyword_id,
            }
            current_mapping.setdefault(keyword_text, []).append(entry)

    if current_keywords:
        batches.append(
            {
                "keywords": current_keywords,
                "mapping": current_mapping,
            }
        )

    return batches


def build_keyword_batches_with_mapping(
    keywords_to_process: Sequence[tuple["BriefKeyword", str]],
    max_batch_size: int,
    max_encoded_len: int = 3500,
) -> list[dict[str, Any]]:
    """
    Build batches of:
        {"keywords": [str, ...], "mapping": {keyword_text: [BriefKeyword, ...]}}
    while enforcing:
    - max_batch_size: max number of keywords per batch
    - max_encoded_len: max URL-encoded length of phrase="k1;k2;..."
    """
    batches: list[dict[str, Any]] = []
    current_keywords: list[str] = []
    current_mapping: dict[str, list["BriefKeyword"]] = {}

    def encoded_len_for(batch_keywords: Iterable[str]) -> int:
        phrase = ";".join(batch_keywords)
        return len(quote_plus(phrase))

    for brief_keyword, keyword_text in keywords_to_process:
        tentative_keywords = current_keywords + [keyword_text]

        # 1) Enforce batch size cap
        if len(tentative_keywords) > max_batch_size:
            if current_keywords:
                batches.append(
                    {
                        "keywords": current_keywords,
                        "mapping": current_mapping,
                    }
                )
            current_keywords = [keyword_text]
            current_mapping = {keyword_text: [brief_keyword]}
            continue

        # 2) Enforce encoded phrase length cap
        tentative_encoded_len = encoded_len_for(tentative_keywords)

        if tentative_encoded_len > max_encoded_len:
            if not current_keywords:
                # Single keyword already too large, still emit it as its own batch
                batches.append(
                    {
                        "keywords": [keyword_text],
                        "mapping": {keyword_text: [brief_keyword]},
                    }
                )
                current_keywords = []
                current_mapping = {}
            else:
                # Close current batch, start new with this keyword
                batches.append(
                    {
                        "keywords": current_keywords,
                        "mapping": current_mapping,
                    }
                )
                current_keywords = [keyword_text]
                current_mapping = {keyword_text: [brief_keyword]}
        else:
            # Safe to add to current batch
            current_keywords = tentative_keywords
            current_mapping.setdefault(keyword_text, []).append(brief_keyword)

    if current_keywords:
        batches.append(
            {
                "keywords": current_keywords,
                "mapping": current_mapping,
            }
        )

    return batches
