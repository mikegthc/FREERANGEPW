import json
from datetime import datetime, timedelta, UTC, date
from typing import Dict, List, Optional, Any

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from arq.worker import Worker
from loguru import logger

from src.app.core.worker.utils import get_deterministic_job_id
from src.app.models.seo import Brief, PerformanceMetrics
from src.app.models.tracked_page import TrackedPage
from src.app.services.google_service import GoogleService
from src.app.utils import get_secret, extract_domain, get_url_performance_insight_ai
from src.app.core.worker.db import get_db_session
from src.app.core.config import settings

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
                        }
                    ]
                }
            ]
        }
        
        # Add keyword filter only if it's not empty
        if brief.focus_keyword and brief.focus_keyword.strip():
            request['dimensionFilterGroups'][0]['filters'].append({
                "dimension": "QUERY",
                "expression": brief.focus_keyword,
                "operator": "CONTAINS"  # Changed from EQUALS to CONTAINS for better matching
            })
        
        try:
            # Execute GSC query
            response = gsc_result.searchanalytics().query(siteUrl=site_url, body=request).execute()
            
            # Process metrics
            metrics = []
            for row in response.get('rows', []):
                date = datetime.strptime(row['keys'][0], '%Y-%m-%d')
                month_year = date.strftime('%B %Y')  # Format as "January 2024"
                metrics.append({
                    'month': month_year,
                    'date': date,  # Keep date for sorting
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
        except Exception as e:
            logger.warning(f"Error querying GSC API: {str(e)}")
            logger.info("Using mock data for testing")
            return []
    except Exception as e:
        logger.error(f"Error in fetch_gsc_metrics: {str(e)}")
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