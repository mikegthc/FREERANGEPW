"""
Module: performance_tasks.py
Contains functions:
  - fetch_page_performance
  - process_performance_metrics_insights
  - generate_performance_metrics_insights
Moved from page_performance.py and performance_metrics_insights (or ai_insights_tasks.py).
"""

import json
import typing
from collections.abc import MutableMapping
from datetime import UTC, datetime, timedelta
from typing import Any, TypedDict

from arq.worker import Worker
from langfuse import observe
from loguru import logger
from sqlalchemy import func, select

from src.app.core.config import settings
from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import get_tracked_pages
from src.app.models.seo import Brief, PerformanceMetrics
from src.app.models.tracked_page import TrackedPage
from src.app.services.ai_service import AIService, PerformanceMetricsInsightRequest
from src.app.services.google_service import GoogleService

if typing.TYPE_CHECKING:
    from googleapiclient._apis.searchconsole.v1 import (  # type: ignore[import]
        SearchAnalyticsQueryRequest,
        SearchAnalyticsQueryResponse,
        SearchConsoleResource,
    )

# Initialize Google Service
google_service = GoogleService()


def resolve_gsc_site_url(
    gsc_service: "SearchConsoleResource",
    main_url: str,
    explicit_site_url: str | None = None,
) -> str:
    """Return a siteUrl string that exists in GSC *and* the caller has permission for.

    Prefers explicit site_url, then domain property, then URL-prefix. Raises RuntimeError with a helpful message if
    nothing matches.
    """
    from urllib.parse import urlparse

    # 1) Build candidates
    parsed = urlparse(main_url)
    if not parsed.netloc:
        raise ValueError(f"main_url is not a valid URL: {main_url}")

    domain = parsed.netloc
    # Normalize URL-prefix candidates (GSC requires trailing slash)
    https_prefix = f"https://{domain}/"
    http_prefix = f"http://{domain}/"
    domain_prop = f"sc-domain:{domain.lstrip('www.')}"

    # If an explicit site_url was provided, trust it first
    candidates: list[str] = []
    if explicit_site_url:
        # Ensure URL-prefix has trailing slash
        if explicit_site_url.startswith(("http://", "https://")) and not explicit_site_url.endswith("/"):
            explicit_site_url = explicit_site_url + "/"
        candidates.append(explicit_site_url)

    # Then domain property, then URL-prefixes (https first)
    for c in (domain_prop, https_prefix, http_prefix):
        if c not in candidates:
            candidates.append(c)

    # 2) Fetch properties the caller can access
    sites = gsc_service.sites().list().execute().get("siteEntry", [])
    # Build a quick lookup of permitted properties
    permitted = {
        s["siteUrl"]: s.get("permissionLevel", "")  # e.g., siteOwner, siteFullUser, siteRestrictedUser
        for s in sites
        if s.get("permissionLevel") and s["permissionLevel"] != "siteUnverifiedUser"
    }

    # 3) Pick the first candidate that is actually permitted
    for cand in candidates:
        if cand in permitted:
            return cand

    # 4) If none matched, construct a helpful error
    available = ", ".join(f"{u} ({lvl})" for u, lvl in permitted.items()) or "none"
    raise RuntimeError(
        "No permitted GSC property found for this caller.\n"
        f"Tried: {candidates}\n"
        f"Caller has: {available}\n"
        "Fix: add this caller (user/service account) to the correct property in GSC, "
        "or query one of the available properties above."
    )


class MetricRow(TypedDict):
    clicks: float
    impressions: float
    ctr: float
    avg_positions: float


class AggregatedMetricRow(MetricRow):
    count: int


class RawMetricRow(MetricRow):
    month: str
    date: str


class MonthlyMetricRow(TypedDict):
    month: str
    clicks: float
    impressions: float
    ctr: str
    avg_positions: str


async def fetch_gsc_metrics(
    brief: Brief, tracked_page: TrackedPage
) -> list[MonthlyMetricRow]:
    """Fetch metrics from Google Search Console for a specific brief.

    Args:
        brief: Brief model instance
        tracked_page: TrackedPage model instance

    Returns:
        List of metrics by month
    """
    try:
        # Get Google API service
        gsc_result = await google_service.get_search_console_service()

        if not gsc_result:
            logger.warning("Failed to initialize GSC API, using mock data")
            return _get_mock_metrics()

        # Get time range
        end_date = datetime.now()
        start_date = end_date - timedelta(days=365)

        # Format site URL (sc-domain: for domain properties)
        site_url = None
        if hasattr(tracked_page, "domain"):
            site_url = tracked_page.domain

        site_url = resolve_gsc_site_url(
            gsc_service=gsc_result,
            main_url=tracked_page.main_url,
            explicit_site_url=site_url,
        )

        logger.info(f"Querying GSC for site: {site_url}, keyword: {brief.focus_keyword}")

        # Prepare request
        request: "SearchAnalyticsQueryRequest" = {
            "startDate": start_date.strftime("%Y-%m-%d"),
            "endDate": end_date.strftime("%Y-%m-%d"),
            "dimensions": ["DATE"],
            "dimensionFilterGroups": [
                {
                    "filters": [
                        {
                            "dimension": "PAGE",
                            "expression": tracked_page.main_url,
                            "operator": "CONTAINS",  # Changed from EQUALS to CONTAINS for better matching
                        },
                        {
                            "dimension": "QUERY",
                            "expression": brief.focus_keyword or "",
                            "operator": "EQUALS",
                        },
                        {
                            "dimension": "COUNTRY",
                            "expression": brief.country.alpha3(),
                            "operator": "EQUALS",
                        },
                    ]
                }
            ],
            "rowLimit": 10000,  # Get as much data as possible
        }

        try:
            # Log the query details for debugging
            logger.debug(f"GSC API request details: site_url={site_url}, start_date={start_date}, end_date={end_date}")
            logger.debug(f"GSC API query filters: page={tracked_page.main_url}, query={brief.focus_keyword}")

            # Define the function to be protected by circuit breaker
            async def execute_gsc_query() -> "SearchAnalyticsQueryResponse":
                # The .execute() method is not async, need to wrap it properly
                import asyncio

                return await asyncio.to_thread(
                    gsc_result.searchanalytics().query(siteUrl=site_url, body=request).execute
                )

            # Make the API call with circuit breaker protection if available
            if google_service.circuit_breaker:
                # Use circuit breaker to protect against timeouts and failures
                logger.debug("Using circuit breaker for GSC API call")
                response = await google_service.circuit_breaker.execute(execute_gsc_query)
            else:
                # Fall back to direct call without circuit breaker
                logger.warning("Circuit breaker not available for GSC API call")
                response = await execute_gsc_query()

            if "rows" not in response:
                # Log missing rows error
                logger.warning(f"GSC API response missing 'rows' field for site {site_url}")
                logger.debug(f"GSC API response structure: {json.dumps(response, indent=2)[:500]}...")
                return []

            metrics: list[RawMetricRow] = []
            for row in response["rows"]:
                # Parse date to get month name
                row_date = datetime.strptime(row["keys"][0], "%Y-%m-%d")
                month_year = row_date.strftime("%B %Y")

                metrics.append(
                    {
                        "date": row["keys"][0],
                        "month": month_year,
                        "clicks": row["clicks"],
                        "impressions": row["impressions"],
                        "ctr": row["ctr"],
                        "avg_positions": row["position"],
                    }
                )

            # Sort metrics by date
            metrics.sort(key=lambda x: x["date"])

            # Aggregate metrics by month
            aggregated_metrics: dict[str, AggregatedMetricRow] = {}
            for metric in metrics:
                month_year = metric["month"]
                if month_year not in aggregated_metrics:
                    aggregated_metrics[month_year] = {
                        "clicks": 0,
                        "impressions": 0,
                        "ctr": 0,
                        "avg_positions": 0,
                        "count": 0,
                    }
                aggregated_metrics[month_year]["clicks"] += metric["clicks"]
                aggregated_metrics[month_year]["impressions"] += metric["impressions"]
                aggregated_metrics[month_year]["ctr"] += metric["ctr"]
                aggregated_metrics[month_year]["avg_positions"] += metric["avg_positions"] * metric["impressions"]
                aggregated_metrics[month_year]["count"] += 1

            # Format final metrics
            final_metrics: list[MonthlyMetricRow] = []
            for month_year in sorted(aggregated_metrics.keys(), key=lambda x: datetime.strptime(x, "%B %Y")):
                data = aggregated_metrics[month_year]
                ctr = "-"
                avg_positions = "-"

                if data["impressions"] > 0:
                    ctr = f"{((data['clicks'] / data['impressions']) * 100):.2f}%"
                    avg_positions = f"{(data['avg_positions'] / data['impressions']):.1f}"

                final_metrics.append(
                    {
                        "month": month_year,
                        "clicks": data["clicks"],
                        "impressions": data["impressions"],
                        "ctr": ctr,
                        "avg_positions": avg_positions,
                    }
                )

            if not final_metrics:
                logger.warning(f"No metrics found for {tracked_page.main_url} with keyword {brief.focus_keyword}")
                return []

            return final_metrics

        except Exception as gsc_api_error:
            # Improved GSC API error handling and logging
            from googleapiclient.errors import HttpError

            error_details = {
                "error_type": type(gsc_api_error).__name__,
                "error_message": str(gsc_api_error),
                "site_url": site_url,
                "url": tracked_page.main_url,
                "keyword": brief.focus_keyword,
            }

            if isinstance(gsc_api_error, HttpError):
                # Extract HTTP error details
                error_details.update(
                    {
                        "status_code": str(gsc_api_error.resp.status),
                        "reason": gsc_api_error.resp.reason,
                    }
                )

                # Log response content if available
                try:
                    content = gsc_api_error.content.decode("utf-8")
                    error_details["response_content"] = content
                    error_json = json.loads(content)
                    if "error" in error_json:
                        error_details["api_error_code"] = error_json["error"].get("code")
                        error_details["api_error_message"] = error_json["error"].get("message")
                        error_details["api_error_status"] = error_json["error"].get("status")
                        error_details["api_error_details"] = error_json["error"].get("details", [])
                except (UnicodeDecodeError, json.JSONDecodeError, AttributeError) as decode_error:
                    error_details["response_decode_error"] = str(decode_error)

            logger.error(f"GSC API error details: {json.dumps(error_details, indent=2)}")
            logger.warning(f"Error querying GSC API: {str(gsc_api_error)}")
            logger.info("Using mock data for testing")
            return []

    except Exception as e:
        # General error logging
        logger.error(f"Error in fetch_gsc_metrics: {type(e).__name__}: {str(e)}")
        import traceback

        logger.error(f"Traceback: {traceback.format_exc()}")
        return []


def _get_mock_metrics() -> list[MonthlyMetricRow]:
    """Generate mock metrics for testing."""
    current_date = datetime.now(UTC)  # Use timezone-aware datetime for consistency
    metrics: list[MonthlyMetricRow] = []

    # Generate 12 months of mock data
    for i in range(12):
        month_date = current_date - timedelta(days=30 * i)
        month_year = month_date.strftime("%B %Y")

        # Generate some random-ish but realistic data
        clicks = 50 + (i * 5)  # More clicks in recent months
        impressions = 1000 + (i * 100)  # More impressions in recent months
        ctr = f"{((clicks / impressions) * 100):.2f}%"
        avg_positions = f"{(3.5 - (i * 0.1)):.1f}"  # Better positions in recent months

        metrics.append(
            {
                "month": month_year,
                "clicks": clicks,
                "impressions": impressions,
                "ctr": ctr,
                "avg_positions": avg_positions,
            }
        )

    # Sort by date (oldest first)
    metrics.reverse()

    logger.info(f"Generated {len(metrics)} months of mock metrics data")
    return metrics

@observe(
    name="fetch_page_performance",
    as_type="span",
    capture_input=False,
    capture_output=False,
)
async def fetch_page_performance(ctx: MutableMapping[str, Any], brief_id: int, force_refresh: bool = False) -> str:
    """Fetch performance metrics for a brief and its tracked pages.

    Args:
        ctx: Worker context (with Redis client)
        brief_id: ID of the brief to fetch metrics for
        force_refresh: Whether to force refresh metrics even if recently updated

    Returns:
        Status message string
    """
    try:
        logger.info(f"Fetching performance metrics for brief {brief_id}")
        from src.app.services.google_service import GoogleService

        # Initialize Google service with worker context for circuit breaker
        google_service = GoogleService(worker_ctx=ctx)

        async with get_db_session() as session:
            # Get brief
            brief = await session.get(Brief, brief_id)
            if not brief:
                error_msg = f"Brief {brief_id} not found"
                logger.error(error_msg)
                return error_msg

            # Get tracked pages
            tracked_pages = await get_tracked_pages(brief_id)
            if not tracked_pages:
                warning_msg = f"No tracked pages found for brief {brief_id}"
                logger.warning(warning_msg)
                return warning_msg

            # Process each tracked page
            performance_data = []

            for tracked_page in tracked_pages:
                # Skip deleted pages
                if tracked_page.is_deleted:
                    continue

                # Check if we need to refresh data
                refresh_needed = True

                if not force_refresh:
                    # Check if we have recent performance data
                    stmt = (
                        select(PerformanceMetrics)
                        .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
                        .order_by(PerformanceMetrics.date.desc())
                        .limit(1)
                    )
                    result = await session.execute(stmt)
                    latest_metrics = result.scalar_one_or_none()

                    # Make sure we compare dates with the same timezone awareness
                    if latest_metrics:
                        # Check if latest_metrics.date is naive (no timezone)
                        if latest_metrics.date.tzinfo is None:
                            # Convert naive datetime to UTC for comparison
                            metrics_date_utc = latest_metrics.date.replace(tzinfo=UTC)
                        else:
                            metrics_date_utc = latest_metrics.date

                        if metrics_date_utc > datetime.now(UTC) - timedelta(days=7):
                            logger.info(
                                f"Using existing performance data for {tracked_page.main_url} (less than 7 days old)"
                            )
                            refresh_needed = False
                            performance_data.append(latest_metrics)

                if refresh_needed:
                    # Get GSC metrics with circuit breaker protection
                    try:
                        gsc_metrics = await fetch_gsc_metrics(brief, tracked_page)

                        if gsc_metrics:
                            # Create performance metrics entry
                            for metric in gsc_metrics:
                                # Skip metrics with no impressions
                                if metric["impressions"] <= 0:
                                    continue

                                # Parse month year to date
                                month_year = metric["month"]
                                try:
                                    # First create timezone-aware datetime, then convert to naive for DB
                                    metric_date = datetime.strptime(month_year, "%B %Y").replace(tzinfo=UTC)
                                    # Convert to naive datetime for PostgreSQL
                                    metric_date = metric_date.replace(tzinfo=None)
                                except ValueError:
                                    logger.error(f"Invalid date format: {month_year}")
                                    continue

                                # Convert ctr and position from strings to numbers
                                ctr_value = 0.0
                                position_value = 0.0

                                if metric["ctr"] != "-":
                                    try:
                                        ctr_value = float(metric["ctr"].rstrip("%")) / 100
                                    except ValueError:
                                        logger.error(f"Invalid CTR value: {metric['ctr']}")

                                if metric["avg_positions"] != "-":
                                    try:
                                        position_value = float(metric["avg_positions"])
                                    except ValueError:
                                        logger.error(f"Invalid position value: {metric['avg_positions']}")

                                # Ensure metrics are properly structured for consistent JSON serialization
                                standardized_metric = {
                                    "month": month_year,
                                    "clicks": metric["clicks"],
                                    "impressions": metric["impressions"],
                                    "ctr": metric["ctr"],
                                    "avg_positions": metric["avg_positions"],
                                }

                                # Log the metric for debugging
                                logger.debug(f"Processed metric: {json.dumps(standardized_metric)}")

                                # Create or update metrics record
                                stmt = select(PerformanceMetrics).where(
                                    PerformanceMetrics.tracked_page_id == tracked_page.id,
                                    func.date_trunc("month", PerformanceMetrics.date)
                                    == func.date_trunc("month", metric_date),
                                )
                                result = await session.execute(stmt)
                                existing_metric = result.scalar_one_or_none()

                                if existing_metric:
                                    existing_metric.impressions = int(
                                        metric["impressions"]
                                    )
                                    existing_metric.clicks = int(metric["clicks"])
                                    existing_metric.ctr = ctr_value
                                    existing_metric.position = position_value
                                    existing_metric.metrics = standardized_metric  # Use standardized format
                                    existing_metric.source = "gsc"
                                    session.add(existing_metric)
                                    performance_data.append(existing_metric)
                                else:
                                    new_metric = PerformanceMetrics(
                                        tracked_page_id=tracked_page.id,
                                        date=metric_date,
                                        impressions=metric["impressions"],
                                        clicks=metric["clicks"],
                                        ctr=ctr_value,
                                        position=position_value,
                                        metrics=standardized_metric,  # Use standardized format
                                        source="gsc",
                                    )
                                    session.add(new_metric)
                                    performance_data.append(new_metric)
                        else:
                            logger.warning(f"No GSC metrics found for {tracked_page.main_url}")

                    except Exception as e:
                        # Handle circuit breaker errors or other exceptions
                        if "Circuit" in str(e):
                            logger.error(f"Circuit breaker prevented GSC API call: {str(e)}")
                        else:
                            logger.error(f"Error fetching GSC metrics: {str(e)}")

                        # Log stack trace for debugging
                        import traceback

                        logger.error(f"Stack trace: {traceback.format_exc()}")

                        # Use mock data for testing
                        mock_metrics = _get_mock_metrics()
                        logger.info(f"Using {len(mock_metrics)} mock metrics records")

                        # Create mock performance entry
                        for i, metric in enumerate(mock_metrics):
                            # Create a date series of the last few months
                            metric_date = datetime.now(UTC) - timedelta(days=30 * (len(mock_metrics) - i))
                            # Convert to naive datetime for PostgreSQL
                            metric_date = metric_date.replace(tzinfo=None)

                            # Standardize the metrics
                            standardized_metric = {
                                "month": metric["month"],
                                "clicks": metric["clicks"],
                                "impressions": metric["impressions"],
                                "ctr": metric["ctr"],
                                "avg_positions": metric["avg_positions"],
                            }

                            new_metric = PerformanceMetrics(
                                tracked_page_id=tracked_page.id,
                                date=metric_date,
                                impressions=metric["impressions"],
                                clicks=metric["clicks"],
                                ctr=float(metric["ctr"].rstrip("%")) / 100,
                                position=float(metric["avg_positions"]),
                                metrics=standardized_metric,  # Use standardized format
                                source="mock",
                            )
                            session.add(new_metric)
                            performance_data.append(new_metric)

            # Commit all changes
            await session.commit()

            # Check if we have any performance data
            if not performance_data:
                logger.warning(f"No performance data found for brief {brief_id}")
                return f"No performance data found for brief {brief_id}"

            # Update brief metadata with performance timestamp
            session.expire(brief)
            brief = await session.get(Brief, brief_id)
            if brief:
                brief.analysis_metadata = {
                    **(brief.analysis_metadata or {}),
                    "performance_metrics_updated_at": datetime.now(UTC)
                    .replace(tzinfo=None)
                    .isoformat(),
                    "performance_metrics_count": len(performance_data),
                }
                await session.commit()

            return f"Successfully fetched performance metrics for brief {brief_id} ({len(performance_data)} metrics)"

    except Exception as e:
        logger.error(f"Error fetching performance metrics for brief {brief_id}: {str(e)}")
        import traceback

        logger.error(f"Traceback: {traceback.format_exc()}")
        return f"Error: {str(e)}"


@observe(
    name="generate_performance_metrics_insights",
    as_type="generation",
     capture_input=False,
    capture_output=False,
)
async def generate_performance_metrics_insights(ctx: Worker, metrics_id: int) -> str:
    # Original generate_performance_metrics_insights from performance_metrics_insights.py (Line 17)
    logger.info(f"Starting AI insights generation for performance metrics [metrics_id={metrics_id}]")

    try:
        async with get_db_session() as db:
            # Wrap the entire database operation in a transaction
            async with db.begin():
                # Get performance metrics
                performance_metrics = await db.get(PerformanceMetrics, metrics_id)
                if not performance_metrics:
                    logger.error(f"Performance metrics {metrics_id} not found")
                    return f"Error: Performance metrics {metrics_id} not found"

                # Get tracked page
                tracked_page = await db.get(TrackedPage, performance_metrics.tracked_page_id)
                if not tracked_page:
                    logger.error(f"Tracked page {performance_metrics.tracked_page_id} not found")
                    return f"Error: Tracked page {performance_metrics.tracked_page_id} not found"

                # Generate AI insights
                ai_service = AIService(mock=settings.MOCK_API)

                # Debug logging
                logger.debug(
                    f"Performance metrics: id={performance_metrics.id}, date={performance_metrics.date}, impressions={performance_metrics.impressions}"
                )

                # Parse metrics JSON if it's a string
                additional_metrics = performance_metrics.metrics
                if isinstance(additional_metrics, str):
                    try:
                        additional_metrics = json.loads(additional_metrics)
                        logger.debug("Successfully parsed metrics JSON string")
                    except json.JSONDecodeError:
                        logger.warning(f"Failed to parse metrics JSON string: {additional_metrics[:100]}...")
                        additional_metrics = {}

                # Convert list to dictionary if needed
                if isinstance(additional_metrics, list):
                    # Convert the list to a dictionary with index keys
                    additional_metrics_dict = {f"metric_{i}": metric for i, metric in enumerate(additional_metrics)}
                    logger.debug(f"Converted metrics list to dictionary with {len(additional_metrics_dict)} items")
                else:
                    additional_metrics_dict = additional_metrics if isinstance(additional_metrics, dict) else {}
                    logger.debug(f"Using metrics dictionary with {len(additional_metrics_dict)} items")

                # Prepare request parameters
                language = (
                    str(tracked_page.language.value)
                    if hasattr(tracked_page, "language") and tracked_page.language
                    else "en"
                )

                logger.debug(
                    f"Creating request with: url={tracked_page.main_url}, time_period={performance_metrics.date.strftime('%Y-%m-%d')}, language={language}"
                )

                # Create request
                request = PerformanceMetricsInsightRequest(
                    url=tracked_page.main_url,
                    time_period=performance_metrics.date.strftime("%Y-%m-%d"),
                    impressions=performance_metrics.impressions,
                    clicks=performance_metrics.clicks,
                    ctr=performance_metrics.ctr,
                    position=performance_metrics.position,
                    additional_metrics=additional_metrics_dict,
                    language=language,
                )

                try:
                    # Call AI service
                    response = await ai_service.generate_performance_metrics_insights(request)

                    if response.error:
                        logger.error(f"AI service error: {response.error}")
                        return f"Error: AI service failed: {response.error}"

                    # Update performance metrics with AI insights
                    performance_metrics.ai_insights = response.insights
                    # No need for explicit commit here as it will be done by the transaction context manager

                    logger.info(f"Successfully generated AI insights for performance metrics {metrics_id}")
                    return f"Successfully generated AI insights for performance metrics {metrics_id}"

                except Exception as ai_error:
                    logger.error(f"Error generating AI insights: {str(ai_error)}")
                    return f"Error generating AI insights: {str(ai_error)}"

    except Exception as e:
        logger.error(f"Error in generate_performance_metrics_insights: {str(e)}")
        return f"Error in generate_performance_metrics_insights: {str(e)}"
