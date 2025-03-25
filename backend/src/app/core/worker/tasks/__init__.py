"""Task module exports."""
from .competitor_tasks import (
    competitor_page_scrape,
    generate_competitor_ai_insights,
    analyze_competitor_content,
    scrape_competitor
)
from .keyword_tasks import (
    extract_keywords,
    process_keyword_placement_for_graph,
    calculate_competitor_usage_and_gap,
    score_keywords
)
from .unified_page_analysis import (
    process_unified_content_analysis_for_graph,
    ContentAnalyzer
)
from .tracked_page_tasks import (
    tracked_page_scrape,
    generate_tracked_page_ai_insights
)
from .serp_tasks import serp_api_search
from .brief_tasks import attach_missing_sections
from .performance_tasks import (
    fetch_page_performance,
    generate_performance_metrics_insights
)

__all__ = [
    'competitor_page_scrape',
    'generate_competitor_ai_insights',
    'analyze_competitor_content',
    'scrape_competitor',
    'extract_keywords',
    'process_keyword_placement_for_graph',
    'calculate_competitor_usage_and_gap',
    'score_keywords',
    'process_unified_content_analysis_for_graph',
    'ContentAnalyzer',
    'tracked_page_scrape',
    'generate_tracked_page_ai_insights',
    'serp_api_search',
    'attach_missing_sections',
    'fetch_page_performance',
    'generate_performance_metrics_insights'
]
