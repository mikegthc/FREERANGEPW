import asyncio
import base64
import json
import tempfile
from collections.abc import Generator, Mapping
from typing import Any, cast

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException
from google.ads.googleads.v21.services.services.google_ads_service.client import (
    GoogleAdsServiceClient,
)
from google.ads.googleads.v21.services.services.keyword_plan_idea_service import (
    KeywordPlanIdeaServiceClient,
)
from google.ads.googleads.v21.services.services.keyword_plan_idea_service.pagers import (
    GenerateKeywordIdeasPager,
)
from google.ads.googleads.v21.services.types.keyword_plan_idea_service import (
    GenerateKeywordHistoricalMetricsRequest,
    GenerateKeywordHistoricalMetricsResponse,
)
from loguru import logger
from pydantic import BaseModel, Field

from src.app.core.utils.circuit_breaker import CircuitBreaker

# Constants
CIRCUIT_BREAKER_TIMEOUT = 60.0  # seconds


class GoogleAdsKeywordResponse(BaseModel):
    data: list[dict[str, Any]] = Field(
        default_factory=list, description="The list of related keywords"
    )
    error: str | None = Field(default=None, description="The error message, if any")


class GoogleAdsService:
    """Service for interacting with Google Ads API."""

    def __init__(self, worker_ctx: Mapping[str, Any] | None = None):
        # Then try to get credentials from settings
        try:
            from src.app.core.config import settings

            json_key_base64 = settings.GOOGLE_ADS_JSON_KEY_BASE64
            impersonated_email = settings.GOOGLE_ADS_IMPERSONATED_EMAIL
            developer_token = settings.GOOGLE_ADS_DEVELOPER_TOKEN
            login_customer_id = settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID
            customer_id = settings.GOOGLE_ADS_CUSTOMER_ID
        except ImportError:
            logger.warning("Could not import settings, falling back to environment variables")

        # Initialize circuit breaker for Google Ads API protection
        self.circuit_breaker = cast(
            CircuitBreaker,
            (
                worker_ctx.get("google_ads_circuit")
                if worker_ctx and "google_ads_circuit" in worker_ctx
                else CircuitBreaker(
                    "google-ads-api", failure_threshold=5, recovery_timeout=60, timeout=CIRCUIT_BREAKER_TIMEOUT
                )
            ),
        )
        logger.info(f"Initialized GoogleAdsService with circuit breaker: {self.circuit_breaker.name}")

        # Verify all required credentials are present
        if not all([json_key_base64, impersonated_email, developer_token, login_customer_id]):
            logger.error("Missing required Google Ads credentials")
            missing = []
            if not json_key_base64:
                missing.append("GOOGLE_ADS_JSON_KEY_BASE64")
            if not impersonated_email:
                missing.append("GOOGLE_ADS_IMPERSONATED_EMAIL")
            if not developer_token:
                missing.append("GOOGLE_ADS_DEVELOPER_TOKEN")
            if not login_customer_id:
                missing.append("GOOGLE_ADS_LOGIN_CUSTOMER_ID")
            if not customer_id:
                missing.append("GOOGLE_ADS_CUSTOMER_ID")
            logger.error(f"Missing credentials: {', '.join(missing)}")
            return None

        try:
            # Decode base64 JSON key content
            json_key_content = base64.b64decode(json_key_base64).decode("utf-8")
            # Validate JSON format
            json.loads(json_key_content)
        except Exception as e:
            logger.error(f"Invalid base64 or JSON format: {str(e)}")
            return None

        # Create a temporary file to store the JSON key
        temp_file = tempfile.NamedTemporaryFile(mode="w", delete=False)
        temp_file.write(json_key_content)
        temp_file.close()

        logger.debug("Attempting to create Google Ads client with config")

        # Create and return the Google Ads client
        self.client = GoogleAdsClient.load_from_dict(
            {
                "json_key_file_path": temp_file.name,
                "impersonated_email": impersonated_email,
                "developer_token": developer_token,
                "login_customer_id": login_customer_id.replace(
                    "-", ""
                ),  # Remove any hyphens
                "use_proto_plus": True,
            }
        )
        logger.info("Successfully created Google Ads client")

    async def _execute_generate_keyword_ideas(
        self,
        keyword_plan_idea_service: KeywordPlanIdeaServiceClient,
        request: Any,
    ) -> GenerateKeywordIdeasPager:
        """Execute the generate_keyword_ideas call in a thread pool.

        This allows the synchronous SDK call to be wrapped with the circuit breaker.
        """
        return await asyncio.to_thread(
            keyword_plan_idea_service.generate_keyword_ideas, request=request
        )

    async def get_keyword_ideas(
        self,
        customer_id: str,
        language: str = "de",
        keyword_texts: list[str] | None = None,
        page_url: str | None = None,
        country_code: str = "DE",
    ) -> GenerateKeywordIdeasPager:
        keyword_plan_idea_service: KeywordPlanIdeaServiceClient = (
            self.client.get_service("KeywordPlanIdeaService", version="v21")
        )
        keyword_plan_network = self.client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH_AND_PARTNERS

        language_id = await self.get_language_constant_by_code(customer_id, language)
        # print(f"Language ID for {country_code} is {language_id}")
        language_rn = self.client.get_service(
            "GoogleAdsService", version="v21"
        ).language_constant_path(str(language_id))

        # Either keywords or a page_url are required to generate keyword ideas
        # so this raises an error if neither are provided.
        if not (keyword_texts or page_url):
            raise ValueError("At least one of keywords or page URL is required, but neither was specified.")

        # Only one of the fields "url_seed", "keyword_seed", or
        # "keyword_and_url_seed" can be set on the request, depending on whether
        # keywords, a page_url or both were passed to this function.
        request = self.client.get_type("GenerateKeywordIdeasRequest")
        request.customer_id = customer_id
        request.language = language_rn

        resource_name = await self.get_geo_target_constant_by_country_code(country_code, customer_id)
        request.geo_target_constants.append(resource_name)
        # print(f"resource_name: {resource_name}")

        request.include_adult_keywords = False
        request.keyword_plan_network = keyword_plan_network

        # To generate keyword ideas with only a page_url and no keywords we need
        # to initialize a UrlSeed object with the page_url as the "url" field.
        if not keyword_texts and page_url:
            request.url_seed.url = page_url

        # To generate keyword ideas with only a list of keywords and no page_url
        # we need to initialize a KeywordSeed object and set the "keywords" field
        # to be a list of StringValue objects.
        if keyword_texts and not page_url:
            request.keyword_seed.keywords.extend(keyword_texts)

        # To generate keyword ideas using both a list of keywords and a page_url we
        # need to initialize a KeywordAndUrlSeed object, setting both the "url" and
        # "keywords" fields.
        if keyword_texts and page_url:
            request.keyword_and_url_seed.url = page_url
            request.keyword_and_url_seed.keywords = keyword_texts

        # Execute with circuit breaker protection
        keyword_ideas = await self.circuit_breaker.execute(
            self._execute_generate_keyword_ideas,
            keyword_plan_idea_service,
            request,
        )

        return keyword_ideas

    async def get_geo_target_constant_by_country_code(self, country_code: str, customer_id: str) -> str:
        ga_service: GoogleAdsServiceClient = self.client.get_service(
            "GoogleAdsService", version="v21"
        )
        query = f"""
            SELECT
                geo_target_constant.resource_name,
                geo_target_constant.name,
                geo_target_constant.country_code,
                geo_target_constant.target_type,
                geo_target_constant.status
            FROM geo_target_constant
            WHERE geo_target_constant.country_code = '{country_code}'
            AND geo_target_constant.target_type = 'Country'
            AND geo_target_constant.status = 'ENABLED'
        """

        search_response = ga_service.search(
            customer_id=customer_id,  # Needed only for full GoogleAdsService queries
            query=query,
        )

        for row in search_response:
            return row.geo_target_constant.resource_name  # Or save for later use

        raise ValueError(f"No geo target constant found for country code {country_code}")

    async def get_language_constant_by_code(self, customer_id: str, code: str = "en") -> int:
        ga_service: GoogleAdsServiceClient = self.client.get_service(
            "GoogleAdsService", version="v21"
        )

        query = f"""
            SELECT
                language_constant.resource_name,
                language_constant.id,
                language_constant.code,
                language_constant.name
            FROM language_constant
            WHERE language_constant.code = '{code}'
        """

        response = ga_service.search(customer_id=customer_id, query=query)

        for row in response:
            return row.language_constant.id

        raise ValueError(f"No language found for code: {code}")

    async def _execute_generate_historical_metrics(
        self,
        keyword_plan_idea_service: KeywordPlanIdeaServiceClient,
        request: GenerateKeywordHistoricalMetricsRequest,
    ) -> GenerateKeywordHistoricalMetricsResponse:
        """Execute the generate_keyword_historical_metrics call in a thread pool.

        This allows the synchronous SDK call to be wrapped with the circuit breaker.
        """
        return await asyncio.to_thread(
            keyword_plan_idea_service.generate_keyword_historical_metrics, request=request
        )

    async def get_keywords_volumes(
        self,
        customer_id: str,
        keywords: list[str],
        language: str = "de",
        country_code: str = "DE",
        batch_size: int = 100,
        inter_batch_delay_s: float = 0.2,
    ) -> GoogleAdsKeywordResponse:
        """Enrich a list of keywords with Google Ads Keyword Planner historical metrics.

        Returns a dict keyed by keyword text (as returned by API), each containing:
          - avg_monthly_searches_12m: int | None

        Notes:
          - `avg_monthly_searches` from Google is already "average monthly searches (past 12 months)".
          - Calls are synchronous under the hood; the method is async to match your service API.
        """
        if not keywords:
            return GoogleAdsKeywordResponse(data=[], error=None)

        # Normalize + de-dupe while preserving first original form
        original_by_norm: dict[str, str] = {}
        uniq_keywords: list[str] = []
        for k in keywords:
            if not k:
                continue
            orig = k.strip()
            if not orig:
                continue
            norm = orig.casefold()
            if norm in original_by_norm:
                continue
            original_by_norm[norm] = orig
            uniq_keywords.append(orig)

        # Pre-fill output rows for every input keyword
        out_rows: dict[str, dict[str, Any]] = {
            orig: {"keyword": orig, "volume": None}
            for orig in original_by_norm.values()
        }

        try:
            keyword_plan_idea_service = self.client.get_service(
                "KeywordPlanIdeaService", version="v21"
            )
            keyword_plan_network = (
                self.client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH_AND_PARTNERS
            )

            language_id = await self.get_language_constant_by_code(
                customer_id, language
            )
            language_rn = self.client.get_service(
                "GoogleAdsService", version="v21"
            ).language_constant_path(str(language_id))

            geo_rn = await self.get_geo_target_constant_by_country_code(
                country_code, customer_id
            )

            def chunks(lst: list[str], size: int) -> Generator[list[str]]:
                for i in range(0, len(lst), size):
                    yield lst[i : i + size]

            errors: list[str] = []

            for batch_index, batch in enumerate(
                chunks(uniq_keywords, batch_size), start=1
            ):
                request: GenerateKeywordHistoricalMetricsRequest = self.client.get_type(
                    "GenerateKeywordHistoricalMetricsRequest"
                )
                request.customer_id = customer_id
                request.keywords.extend(batch)
                request.language = language_rn
                request.geo_target_constants.append(geo_rn)
                request.keyword_plan_network = keyword_plan_network

                try:
                    # Execute with circuit breaker protection
                    response: GenerateKeywordHistoricalMetricsResponse = (
                        await self.circuit_breaker.execute(
                            self._execute_generate_historical_metrics,
                            keyword_plan_idea_service,
                            request,
                        )
                    )

                    for row in response.results:
                        kw_text = (row.text or "").strip()
                        if not kw_text:
                            continue

                        norm = kw_text.casefold()
                        orig_c: str | None = original_by_norm.get(norm)
                        if not orig_c:
                            # ignore variants; we only want enrichment for the exact inputs
                            continue

                        metrics = row.keyword_metrics
                        vol = getattr(metrics, "avg_monthly_searches", None)

                        out_rows[orig_c]["volume"] = (
                            int(vol) if vol is not None else None
                        )

                except GoogleAdsException as e:
                    msg = f"Google Ads API error in batch {batch_index}: {e.error.code().name if e.error else str(e)}"
                    errors.append(msg)
                except Exception as e:
                    error_str = str(e).lower()
                    if "circuit" in error_str and "open" in error_str:
                        msg = f"Google Ads circuit breaker open in batch {batch_index}: {str(e)}"
                        logger.warning(msg)
                        errors.append(msg)
                    else:
                        msg = f"Google Ads API error in batch {batch_index}: {str(e)}"
                        errors.append(msg)

                # light pacing to be polite to API
                if inter_batch_delay_s and len(batch) == batch_size:
                    await asyncio.sleep(inter_batch_delay_s)

            # Convert to list
            data = list(out_rows.values())

            # If everything failed, return placeholders for all keywordss
            if errors and all(r["volume"] is None for r in data):
                return GoogleAdsKeywordResponse(
                    data=data,
                    error="Failed to get any keyword data: "
                    + "; ".join(errors[:3])
                    + (f" (and {len(errors)-3} more)" if len(errors) > 3 else ""),
                )

            # Partial errors
            if errors:
                return GoogleAdsKeywordResponse(
                    data=data,
                    error=f"Partial success with {len(errors)} errors",
                )

            return GoogleAdsKeywordResponse(data=data, error=None)

        except Exception as e:
            # catastrophic failure: still return same shape placeholders
            return GoogleAdsKeywordResponse(
                data=list(out_rows.values()),
                error=f"Google Ads enrichment failed: {str(e)}",
            )
