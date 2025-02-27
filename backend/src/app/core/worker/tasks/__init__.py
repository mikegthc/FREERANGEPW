"""
Task modules for background processing.
"""

from src.app.core.worker.tasks.page_performance import fetch_page_performance, fetch_gsc_metrics
from src.app.core.worker.tasks.keyword_placement import analyze_and_create_keyword_placements

# Make sure all functions are properly exported
__all__ = [
    'fetch_page_performance',
    'fetch_gsc_metrics',
    'analyze_and_create_keyword_placements',
] 