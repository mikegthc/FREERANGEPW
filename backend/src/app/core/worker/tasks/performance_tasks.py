"""
Module: performance_tasks.py
Contains functions:
  - fetch_page_performance
  - process_performance_metrics_insights
  - generate_performance_metrics_insights
Moved from page_performance.py and performance_metrics_insights (or ai_insights_tasks.py).
"""

from typing import Optional, List, Dict, Any
import asyncio
from loguru import logger
from sqlalchemy import select
from arq import Worker
from src.app.core.worker.db import get_db_session
from src.app.core.worker.utils import get_deterministic_job_id, get_tracked_pages
from src.app.models.seo import PerformanceMetrics
from src.app.models.serp import BriefCompetitor
from src.app.models.tracked_page import TrackedPage
import json
from datetime import datetime, timedelta, UTC, date
from typing import Dict, List, Optional, Any
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from arq.worker import Worker
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.models.seo import Brief, PerformanceMetrics
from src.app.services.google_service import GoogleService
from src.app.utils import get_secret, extract_domain
from src.app.core.config import settings
from sqlalchemy.dialects.postgresql import insert as pg_insert
from typing import Dict, Any, Optional
from src.app.services.ai_service import AIService, PerformanceMetricsInsightRequest

# Initialize Google Service
google_service = GoogleService()

async def fetch_gsc_metrics(brief: Brief, tracked_page: TrackedPage) -> List[Dict[str, Any]]:
    """
    Fetch metrics from Google Search Console for a specific brief.
    
    Args:
        brief: Brief model instance
        tracked_page: TrackedPage model instance
        
    Returns:
        List of metrics by month
    """
    try:
        gsc_result = await google_service.get_search_console_service()
        
        if not gsc_result:
            logger.error("Failed to initialize Google Search Console service")
            return []
        
        # Set date range (last 12 months)
        end_date = datetime.now(UTC).date()
        start_date = end_date - timedelta(days=365)
        
        # Extract domain from URL and ensure proper format
        site_url = extract_domain(tracked_page.main_url)
        # GSC requires the site URL to be prefixed with sc-domain: for domain properties
        # or http:// or https:// for URL-prefix properties
        if not site_url.startswith(('http://', 'https://', 'sc-domain:')):
            site_url = f"sc-domain:{site_url}"
            
        logger.info(f"Querying GSC for site: {site_url}, keyword: {brief.focus_keyword}")
        
        # Prepare request
        request = {
            'startDate': start_date.strftime('%Y-%m-%d'),
            'endDate': end_date.strftime('%Y-%m-%d'),
            'dimensions': ['DATE'],
            'dimensionFilterGroups': [
                {
                    'filters': [
                        {
                            "dimension": "PAGE",
                            "expression": tracked_page.main_url,
                            "operator": "CONTAINS"  # Changed from EQUALS to CONTAINS for better matching
                        },
                        {
                            "dimension": "QUERY",
                            "expression": brief.focus_keyword,
                            "operator": "CONTAINS"
                        }
                    ]
                }
            ],
            'rowLimit': 10000  # Get as much data as possible
        }
        
        try:
            # Log the query details for debugging
            logger.debug(f"GSC API request details: site_url={site_url}, start_date={start_date}, end_date={end_date}")
            logger.debug(f"GSC API query filters: page={tracked_page.main_url}, query={brief.focus_keyword}")
            
            # Make the API call
            response = gsc_result.searchanalytics().query(siteUrl=site_url, body=request).execute()
            
            if 'rows' not in response:
                # Log missing rows error
                logger.warning(f"GSC API response missing 'rows' field for site {site_url}")
                logger.debug(f"GSC API response structure: {json.dumps(response, indent=2)[:500]}...")
                return []
            
            metrics = []
            for row in response['rows']:
                # Parse date to get month name
                row_date = datetime.strptime(row['keys'][0], '%Y-%m-%d')
                month_year = row_date.strftime('%B %Y')
                
                metrics.append({
                    'date': row['keys'][0],
                    'month': month_year,
                    'clicks': row['clicks'],
                    'impressions': row['impressions'],
                    'ctr': row['ctr'],
                    'avg_positions': row['position']
                })
            
            # Sort metrics by date
            metrics.sort(key=lambda x: x['date'])
            
            # Aggregate metrics by month
            aggregated_metrics = {}
            for metric in metrics:
                month_year = metric['month']
                if month_year not in aggregated_metrics:
                    aggregated_metrics[month_year] = {
                        'clicks': 0,
                        'impressions': 0,
                        'ctr': 0,
                        'avg_positions': 0,
                        'count': 0
                    }
                aggregated_metrics[month_year]['clicks'] += metric['clicks']
                aggregated_metrics[month_year]['impressions'] += metric['impressions']
                aggregated_metrics[month_year]['ctr'] += metric['ctr']
                aggregated_metrics[month_year]['avg_positions'] += metric['avg_positions'] * metric['impressions']
                aggregated_metrics[month_year]['count'] += 1
            
            # Format final metrics
            final_metrics = []
            for month_year in sorted(aggregated_metrics.keys(), key=lambda x: datetime.strptime(x, '%B %Y')):
                data = aggregated_metrics[month_year]
                ctr = "-"
                avg_positions = "-"
                
                if data['impressions'] > 0:
                    ctr = f"{((data['clicks'] / data['impressions']) * 100):.2f}%"
                    avg_positions = f"{(data['avg_positions'] / data['impressions']):.1f}"
                
                final_metrics.append({
                    'month': month_year,
                    'clicks': data['clicks'],
                    'impressions': data['impressions'],
                    'ctr': ctr,
                    'avg_positions': avg_positions
                })
            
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
                "keyword": brief.focus_keyword
            }
            
            if isinstance(gsc_api_error, HttpError):
                # Extract HTTP error details
                error_details.update({
                    "status_code": gsc_api_error.resp.status,
                    "reason": gsc_api_error.resp.reason,
                })
                
                # Log response content if available
                try:
                    content = gsc_api_error.content.decode('utf-8')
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

def _get_mock_metrics() -> List[Dict[str, Any]]:
    """Generate mock metrics for testing."""
    current_date = datetime.now(UTC)  # Use timezone-aware datetime for consistency
    metrics = []
    
    # Generate 12 months of mock data
    for i in range(12):
        month_date = current_date - timedelta(days=30 * i)
        month_year = month_date.strftime('%B %Y')
        
        # Generate some random-ish but realistic data
        clicks = 50 + (i * 5)  # More clicks in recent months
        impressions = 1000 + (i * 100)  # More impressions in recent months
        ctr = f"{((clicks / impressions) * 100):.2f}%"
        avg_positions = f"{(3.5 - (i * 0.1)):.1f}"  # Better positions in recent months
        
        metrics.append({
            'month': month_year,
            'clicks': clicks,
            'impressions': impressions,
            'ctr': ctr,
            'avg_positions': avg_positions
        })
    
    # Sort by date (oldest first)
    metrics.reverse()
    
    logger.info(f"Generated {len(metrics)} months of mock metrics data")
    return metrics

async def fetch_page_performance(
    ctx: Worker, 
    brief_id: int, 
    force_refresh: bool = False
) -> str:
    """
    Fetch performance data from Google Search Console for a specific brief.
    
    Args:
        ctx: Worker context
        brief_id: ID of the brief to fetch performance for
        force_refresh: Whether to force refresh the data even if it exists
        
    Returns:
        A string indicating success or failure
    """
    job_id = get_deterministic_job_id("fetch_page_performance", brief_id)
    logger.info(f"Starting page performance fetch for brief {brief_id} (job_id: {job_id})")

    force_refresh = True
    
    try:
        # Use get_db_session instead of db_pool
        async with get_db_session() as session:
            # Get brief
            result = await session.execute(
                select(Brief)
                .where(Brief.id == brief_id)
                .where(Brief.is_deleted == False)  # noqa: E712
            )
            brief = result.scalar_one_or_none()
            
            if not brief:
                logger.error(f"Brief {brief_id} not found")
                return f"Error: Brief {brief_id} not found"
            
            # Get tracked page for this brief
            tracked_page_result = await session.execute(
                select(TrackedPage)
                .where(TrackedPage.brief_id == brief_id)
                .where(TrackedPage.is_deleted == False)  # noqa: E712
                .limit(1)
            )
            tracked_page = tracked_page_result.scalar_one_or_none()
            
            if not tracked_page:
                logger.error(f"No tracked page found for brief {brief_id}")
                return f"Error: No tracked page found for brief {brief_id}"
            
            # Check if we already have performance data and not forcing refresh
            if not force_refresh:
                performance = await session.execute(
                    select(PerformanceMetrics)
                    .where(PerformanceMetrics.tracked_page_id == tracked_page.id)
                    .order_by(PerformanceMetrics.id.desc())
                    .limit(1)
                )
                existing_performance = performance.scalar_one_or_none()
                
                if existing_performance:
                    # Check if performance data is less than 7 days old
                    # Convert existing_performance.date to timezone-aware if it's naive
                    current_time = datetime.now(UTC)
                    existing_date = existing_performance.date
                    
                    # Check if existing_date is naive (has no timezone info)
                    if existing_date.tzinfo is None:
                        # Make it timezone-aware by assuming it's in UTC
                        existing_date = existing_date.replace(tzinfo=UTC)
                    
                    # Now both datetimes are timezone-aware and can be compared
                    if (current_time - existing_date).days < 7:
                        logger.info(f"Using existing performance data for brief {brief_id}")
                        return f"Success: Using existing performance data for brief {brief_id}"
            
            # Fetch performance data from Google Search Console
            metrics = await fetch_gsc_metrics(brief, tracked_page)
            
            if not metrics:
                logger.warning(f"No performance data found for brief {brief_id}")
                return f"Warning: No performance data found for brief {brief_id}"
            
            # Calculate total clicks and impressions for metrics
            total_clicks = sum(metric.get('clicks', 0) for metric in metrics)
            total_impressions = sum(metric.get('impressions', 0) for metric in metrics)
            
            if total_clicks == 0 and total_impressions == 0:
                logger.warning(f"No performance data (clicks/impressions) found for brief {brief_id}")
                return f"Warning: No performance data found for brief {brief_id}"
            
            
            # Calculate average position
            avg_position = 0
            if total_impressions > 0:
                # Extract numeric values from avg_positions strings
                position_values = []
                for metric in metrics:
                    pos_str = metric.get('avg_positions', '0')
                    if isinstance(pos_str, str) and pos_str != "-":
                        try:
                            position_values.append(float(pos_str))
                        except ValueError:
                            pass
                
                if position_values:
                    avg_position = sum(position_values) / len(position_values)
            
            # Calculate CTR
            ctr = 0
            if total_impressions > 0:
                ctr = (total_clicks / total_impressions)
            
            # Get current date (without timezone for consistency)
            # Use only the date part (year, month, day) without time to ensure we're updating records for the same day
            current_date = date.today()
            
            # Check if we already have a record for this tracked page for today
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            from src.app.models.seo import PerformanceMetrics
            
            # First, check if we already have a record for today
            stmt = select(PerformanceMetrics).where(
                PerformanceMetrics.tracked_page_id == tracked_page.id,
                func.date(PerformanceMetrics.date) == current_date
            )
            result = await session.execute(stmt)
            existing_metrics = result.scalar_one_or_none()
            
            if existing_metrics:
                # Update existing record
                logger.info(f"Updating existing performance metrics record ID: {existing_metrics.id}")
                existing_metrics.impressions = total_impressions
                existing_metrics.clicks = total_clicks
                existing_metrics.ctr = ctr
                existing_metrics.position = avg_position
                existing_metrics.metrics = json.dumps(metrics)
                existing_metrics.insights = None
                await session.commit()
            else:
                # Create new record
                logger.info("Creating new performance metrics record")
                new_performance = PerformanceMetrics(
                    tracked_page_id=tracked_page.id,
                    date=datetime.now().replace(tzinfo=None),  # Use current datetime for new records
                    impressions=total_impressions,
                    clicks=total_clicks,
                    ctr=ctr,
                    position=avg_position,
                    metrics=json.dumps(metrics),
                    insights=None,  # Changed from [] to None to match VARCHAR type
                    source="gsc"
                )
                session.add(new_performance)
                await session.commit()
            
            logger.info(f"Successfully fetched and saved performance data for brief {brief_id}")
            return f"Success: Performance data updated for brief {brief_id}"
                
    except Exception as e:
        logger.error(f"Error fetching performance data for brief {brief_id}: {str(e)}")
        return f"Error: {str(e)}"

async def generate_performance_metrics_insights(ctx, metrics_id):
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
                logger.debug(f"Performance metrics: id={performance_metrics.id}, date={performance_metrics.date}, impressions={performance_metrics.impressions}")
                
                # Parse metrics JSON if it's a string
                additional_metrics = performance_metrics.metrics
                if isinstance(additional_metrics, str):
                    try:
                        additional_metrics = json.loads(additional_metrics)
                        logger.debug(f"Successfully parsed metrics JSON string")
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
                language = str(tracked_page.language.value) if hasattr(tracked_page, 'language') and tracked_page.language else "en"
                
                logger.debug(f"Creating request with: url={tracked_page.main_url}, time_period={performance_metrics.date.strftime('%Y-%m-%d')}, language={language}")
                
                # Create request
                request = PerformanceMetricsInsightRequest(
                    url=tracked_page.main_url,
                    time_period=performance_metrics.date.strftime("%Y-%m-%d"),
                    impressions=performance_metrics.impressions,
                    clicks=performance_metrics.clicks,
                    ctr=performance_metrics.ctr,
                    position=performance_metrics.position,
                    additional_metrics=additional_metrics_dict,
                    language=language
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