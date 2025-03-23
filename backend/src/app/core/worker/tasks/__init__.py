# This package contains refactored task modules.

# Re-export functions from individual modules
from .brief_tasks import (
    attach_missing_sections,
)

from .competitor_tasks import (
    competitor_page_scrape,
    analyze_competitor_content,
    generate_competitor_ai_insights,
    process_competitors_for_graph,
)

from .content_analyzer_tasks import (
    process_content_analysis_for_graph,
    analyze_page_content,
)

from .insights_tasks import (
    analyze_and_create_keyword_placements,
)

from .keyword_tasks import (
    extract_keywords_from_snapshot,
    extract_keywords,
    calculate_competitor_usage_and_gap,
    get_related_keywords_semrush,
    get_google_autocomplete_suggestions,
    generate_keywords_from_seed,
    get_keyword_intents,
    get_keyword_embeddings,
    score_keywords,
    get_keyword_data_from_semrush,
)

from .graph_orchestrator import (
    process_brief_with_graph,
)

from .page_analysis_tasks import (
    extract_headings_from_snapshot,
    analyze_page_snapshot,
)

from .performance_tasks import (
    fetch_page_performance,
    generate_performance_metrics_insights,
)

from .serp_tasks import (
    serp_api_search,
)

from .tracked_page_tasks import (
    tracked_page_scrape,
    generate_tracked_page_ai_insights,
    process_tracked_pages_for_graph,
)
