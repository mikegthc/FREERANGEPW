"""Task module exports."""
from .competitor_tasks import (
    competitor_page_scrape,
    generate_competitor_ai_insights,
    analyze_competitor_content,
    scrape_competitor
)
from .keyword_extraction_tasks import (
    extract_keywords,
    extract_keywords_from_snapshot,
    extract_keywords_from_snippets,
    process_keyword_extraction_for_graph,
    calculate_competitor_usage_and_gap,
    score_keywords,
    get_related_keywords_semrush,
    get_google_autocomplete_suggestions,
    get_google_ads_keywords,
    get_keyword_intents,
    get_keyword_embeddings,
    generate_keywords_from_seed,
    get_keyword_data_from_semrush
)
from .insights_tasks import (
    process_ai_insights_for_graph,
    process_tracked_page_insights_core,
    process_competitor_insights_core,
    process_performance_insights_core,
    analyze_and_create_keyword_placements_core,
    process_keyword_placement_for_graph
)
from .unified_page_analysis import (
    process_unified_content_analysis_for_graph,
    ContentAnalyzer,
    analyze_snapshot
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
# Import the optimized semrush data module
from .optimize_semrush_data import (
    process_semrush_data,
    process_semrush_data_for_graph
)

__all__ = [
    # Competitor tasks
    'competitor_page_scrape',
    'generate_competitor_ai_insights',
    'analyze_competitor_content',
    'scrape_competitor',
    
    # Keyword tasks
    'extract_keywords',
    'extract_keywords_from_snapshot',
    'extract_keywords_from_snippets',
    'process_keyword_extraction_for_graph',
    'calculate_competitor_usage_and_gap',
    'score_keywords',
    'get_related_keywords_semrush',
    'get_google_autocomplete_suggestions',
    'get_google_ads_keywords',
    'get_keyword_intents',
    'get_keyword_embeddings',
    'get_keyword_data_from_semrush',
    'process_semrush_data',  # Updated to use the optimized implementation
    'generate_keywords_from_seed',
    
    # Insight tasks
    'process_ai_insights_for_graph',
    'process_tracked_page_insights_core',
    'process_competitor_insights_core',
    'process_performance_insights_core',
    'analyze_and_create_keyword_placements_core',
    'process_keyword_placement_for_graph',
    
    # Page analysis
    'process_unified_content_analysis_for_graph',
    'ContentAnalyzer',
    'analyze_snapshot',
    
    # Tracked page
    'tracked_page_scrape',
    'generate_tracked_page_ai_insights',
    
    # SERP tasks
    'serp_api_search',
    
    # Brief tasks
    'attach_missing_sections',
    
    # Performance tasks
    'fetch_page_performance',
    'generate_performance_metrics_insights',
    
    # Semrush data
    'process_semrush_data_for_graph'
]
