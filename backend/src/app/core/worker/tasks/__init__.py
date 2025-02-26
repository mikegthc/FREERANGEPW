"""
Task modules for background processing.
"""

from src.app.core.worker.tasks.page_performance import fetch_page_performance, fetch_gsc_metrics

__all__ = [
    'fetch_page_performance',
    'fetch_gsc_metrics',
] 