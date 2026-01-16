"""Insights tasks package.

This package contains modular components for AI insights processing,
keyword placement analysis, and related workflows.
For backward compatibility, all public APIs are re-exported from this module.

Modules:
    - keyword_placement: KeywordPlacementAnalyzer class
    - data_fetching: Data retrieval functions
    - placement_storage: Placement storage operations
    - graph_workflow: Graph-based workflow orchestration
    - insights_processing: AI insights processing
    - metadata: Metadata updates and retrieval

Usage:
    # Old import (still works):
    from src.app.core.worker.tasks.insights_tasks import KeywordPlacementAnalyzer

    # New import (also works):
    from src.app.core.worker.tasks.insights.keyword_placement import KeywordPlacementAnalyzer
"""

from .data_fetching import (
    fetch_document_basic_data,
    fetch_keyword_and_heading_data,
    get_competitors,
    get_performance_metrics,
    get_tracked_pages,
)
from .graph_workflow import (
    analyze_and_create_keyword_placements_core,
    process_keyword_placement_for_graph,
)
from .insights_processing import (
    process_ai_insights_for_graph,
    process_competitor_insights_core,
    process_performance_insights_core,
    process_tracked_page_insights_core,
)
from .keyword_placement import KeywordPlacementAnalyzer, KeywordPlacementRequest
from .metadata import get_keyword_placements, update_ai_insights_metadata
from .placement_storage import (
    check_existing_placements,
    create_placements,
    get_keyword_suggestions,
)

__all__ = [
    # Keyword Placement
    "KeywordPlacementAnalyzer",
    "KeywordPlacementRequest",
    # Data Fetching
    "fetch_keyword_and_heading_data",
    "fetch_document_basic_data",
    "get_tracked_pages",
    "get_competitors",
    "get_performance_metrics",
    # Placement Storage
    "get_keyword_suggestions",
    "create_placements",
    "check_existing_placements",
    # Graph Workflow
    "process_keyword_placement_for_graph",
    "analyze_and_create_keyword_placements_core",
    # Insights Processing
    "process_ai_insights_for_graph",
    "process_tracked_page_insights_core",
    "process_competitor_insights_core",
    "process_performance_insights_core",
    # Metadata
    "update_ai_insights_metadata",
    "get_keyword_placements",
]

# Export dictionary for task orchestrator compatibility
exports = {
    "process_keyword_placement_for_graph": process_keyword_placement_for_graph,
    "process_ai_insights_for_graph": process_ai_insights_for_graph,
    "process_tracked_page_insights_core": process_tracked_page_insights_core,
    "process_competitor_insights_core": process_competitor_insights_core,
    "process_performance_insights_core": process_performance_insights_core,
    "get_keyword_suggestions": get_keyword_suggestions,
    "create_placements": create_placements,
    "update_ai_insights_metadata": update_ai_insights_metadata,
    "analyze_and_create_keyword_placements_core": analyze_and_create_keyword_placements_core,
}
