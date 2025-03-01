"""Service for handling Semrush API interactions."""
import logging
from typing import Optional, Dict, Any, List
import csv
import io
import httpx
from pydantic import BaseModel, Field, field_validator
from arq.worker import Retry

from src.app.core.config import settings
from src.app.models.seo import Brief

logger = logging.getLogger(__name__)

# Constants
HTTP_TIMEOUT = 30.0  # seconds
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds
class SemrushKeywordRequest(BaseModel):
    keyword: str = Field(..., description="The search query")
    database: str = Field(..., description="The country code")
    keyword_count: int = Field(default=100, description="The number of keywords to retrieve")
    
    def to_params(self) -> Dict[str, Any]:
        return {
            "key": settings.SEMRUSH_API_KEY,
            "type": "phrase_related",
            "phrase": self.keyword,
            "database": self.database,
            "display_limit": self.keyword_count,
            "export_columns": "Ph,Nq,Kd,In"
        }

class SemrushKeywordDataRequest(BaseModel):
    keywords: List[str] = Field(..., description="List of keywords")
    database: str = Field(..., description="The language code")

    def to_params(self) -> Dict[str, Any]:
        return {
            "type": "phrase_these",
            "key": settings.SEMRUSH_API_KEY,
            "phrase": ";".join(self.keywords),
            "database": self.database,
            "export_columns": "Ph,Nq,Kd,In"
        }
    
class SemrushKeywordResponse(BaseModel):
    data: List[Dict[str, Any]] = Field(..., default_factory=list, description="The list of related keywords")
    error: Optional[str] = Field(None, description="The error message, if any")

class SemrushService:
    """Service for handling Semrush API interactions."""
    def __init__(self, api_key: str = settings.SEMRUSH_API_KEY, mock: bool = False, worker_ctx: Optional[Dict[str, Any]] = None) -> None:
        self.mock = mock
        self.worker_ctx = worker_ctx
        self._client = None
    
    @property
    def client(self) -> httpx.AsyncClient:
        """Lazy initialization of HTTP client."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=HTTP_TIMEOUT,
                limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
            )
        return self._client
    
    async def get_related_keywords(self, request: SemrushKeywordRequest) -> SemrushKeywordResponse:
        """Get keywords for a query."""
        try:
            logger.info(f"{'Mock ' if self.mock else ''}getting keywords for query: {request}")
            
            if self.mock:
                return self._get_mock_keywords(request)
            
            # Make API call
            try:
                response = await self.client.get(
                    settings.SEMRUSH_API_URL,
                    params=request.to_params(),
                )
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
            reader = csv.DictReader(io.StringIO(csv_data), delimiter=';')
            for row in reader:
                row_values = list(row.values())
                results.append({
                    "keyword": row_values[0].lower().strip(),
                    "volume": int(row_values[1]),
                    "kd": int(row_values[2]),
                    "intents": row_values[3].replace(',',"").replace(" ","")
                })
        
            if not results:
                return SemrushKeywordResponse(
                    data=[],
                    error="Failed to get keyword data"
                )
            return SemrushKeywordResponse(
                data=results,
                error=None
            )
        except Exception as e:
            error_msg = f"SemrushAPI error: {str(e)}"
            logger.error(error_msg)
            if "quota" in str(e).lower():
                raise Retry(defer=RETRY_DELAY)
            return SemrushKeywordResponse(
                data=[],
                error=error_msg
            )

    
    def _get_mock_keywords(self, request: SemrushKeywordRequest) -> SemrushKeywordResponse:
        if isinstance(request.keyword, str):
            return SemrushKeywordResponse(
                data=[{"keyword": request.keyword, "volume": 100, "kd": 10, "intents": "01"}],
                error=None
            )    
        return SemrushKeywordResponse(
            data=[{"keyword": keyword, "volume": 100, "kd": 10, "intents": "01"} for keyword in request.keyword],
            error=None
        )
    
    async def get_keyword_data(self, request: SemrushKeywordDataRequest, batch_size: int = 25) -> SemrushKeywordResponse:
        if self.mock:
            return self._get_mock_keyword_data(request)
        results = []
        for i in range(0, len(request.keywords), batch_size):
            try:
                batch = request.keywords[i:i + batch_size]
                try:
                    params = request.to_params()
                    params["phrase"] = ";".join(batch)
                    response = await self.client.get(
                        settings.SEMRUSH_API_URL, 
                        params=params, 
                        follow_redirects=True
                    )
                    response.raise_for_status()
                except httpx.HTTPStatusError as e:
                    print(f"HTTP error occurred: {e}")
                    continue
                except Exception as e:
                    print(f"Unexpected error occurred: {e}")
                    continue

                # Process CSV data from SEMrush
                csv_data = response.text
                logger.debug(f"CSV data: {len(csv_data.split('\n'))} lines")
                reader = csv.DictReader(io.StringIO(csv_data), delimiter=';')
                for row in reader:
                    row_values = list(row.values())
                    results.append({
                        "keyword": row_values[0],
                        "volume": int(row_values[1]),
                        "kd": int(row_values[2]),
                        "intents": row_values[3].replace(',',"").replace(" ","")
                    })
            except Exception as e:
                print(f"Error processing batch: {e}")
                continue
        if not results:
            return SemrushKeywordResponse(
                data=[],
                error="Failed to get keyword data"
            )
        return SemrushKeywordResponse(
            data=results,
            error=None
        )

    def _get_mock_keyword_data(self, request: SemrushKeywordDataRequest, batch_size: int = 100) -> SemrushKeywordResponse:
        return SemrushKeywordResponse(
            data=[{"keyword": keyword, "volume": 100, "kd": 10, "intents": "01"} for keyword in request.keywords],
            error=None
        )
        