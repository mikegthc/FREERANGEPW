"""
Task modules for background processing.
"""

from src.app.core.worker.tasks.page_performance import fetch_page_performance, fetch_gsc_metrics
from src.app.core.worker.tasks.keyword_placement import analyze_and_create_keyword_placements
from src.app.core.worker.tasks.tracked_page_insights import generate_tracked_page_ai_insights
from src.app.core.worker.tasks.performance_metrics_insights import generate_performance_metrics_insights
from src.app.core.worker.tasks.competitor_insights import generate_competitor_insights
from src.app.core.worker.tasks.ai_insights_tasks import (
    process_tracked_page_insights,
    process_competitor_insights,
    process_performance_metrics_insights,
    process_all_ai_insights
)

# Make sure all functions are properly exported
__all__ = [
    'fetch_page_performance',
    'fetch_gsc_metrics',
    'analyze_and_create_keyword_placements',
    'generate_tracked_page_ai_insights',
    'generate_performance_metrics_insights',
    'generate_competitor_insights',
    'process_tracked_page_insights',
    'process_competitor_insights',
    'process_performance_metrics_insights',
    'process_all_ai_insights',
] 