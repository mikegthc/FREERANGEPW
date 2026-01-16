"""Unified page analysis package.

This package contains modular components for page content analysis,
including content analysis, snapshot processing, and brief analysis.
For backward compatibility, all public APIs are re-exported from this module.

Modules:
    - content_analyzer: ContentAnalyzer class for page analysis
    - utils: Utility functions for serialization and snapshot info
    - snapshot_processing: Database operations for snapshots
    - brief_analysis: Brief content analysis workflows
    - page_analysis: Page and snapshot analysis
    - content_generation: Content generation utilities

Usage:
    # Old import (still works):
    from src.app.core.worker.tasks.unified_page_analysis import ContentAnalyzer

    # New import (also works):
    from src.app.core.worker.tasks.unified_page_analysis.content_analyzer import ContentAnalyzer
"""

from .brief_analysis import (
    analyze_content_for_brief,
    process_unified_content_analysis_for_graph,
)
from .content_analyzer import ContentAnalyzer, get_base_url
from .content_generation import generate_page_content
from .page_analysis import analyze_page_content, analyze_snapshot
from .snapshot_processing import (
    fetch_snapshot_data,
    mark_snapshot_analysis_failed,
    update_snapshot_with_analysis,
)
from .utils import Serializable, clean_for_serialization, get_snapshot_info

__all__ = [
    # Content Analyzer
    "ContentAnalyzer",
    "get_base_url",
    # Utils
    "clean_for_serialization",
    "get_snapshot_info",
    "Serializable",
    # Snapshot Processing
    "fetch_snapshot_data",
    "update_snapshot_with_analysis",
    "mark_snapshot_analysis_failed",
    # Brief Analysis
    "analyze_content_for_brief",
    "process_unified_content_analysis_for_graph",
    # Page Analysis
    "analyze_page_content",
    "analyze_snapshot",
    # Content Generation
    "generate_page_content",
]
