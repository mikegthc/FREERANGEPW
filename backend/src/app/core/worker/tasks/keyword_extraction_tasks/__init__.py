"""Keyword extraction package.

This package contains modular components for keyword extraction, processing,
and enrichment. For backward compatibility, all public APIs are re-exported
from this module so existing imports continue to work.

Modules:
    - ai_service: KeywordAIService class for AI-powered keyword operations
    - core: Core extraction functions
    - storage: Database storage functions
    - scoring: Scoring logic and dataclasses
    - competitor_analysis: Competitor usage and gap calculations
    - snapshot_processing: Snapshot processing entry points
    - enrichment: Functions for enriching keywords with embeddings, SEMrush data, and intents
    - keyword_sources: Functions for fetching keywords from external sources
    - orchestration: Keyword data population and manual keyword operations
    - graph_workflow: Graph-based workflow orchestration

Usage:
    # Old import (still works):
    from src.app.core.worker.tasks.keyword_extraction_tasks import score_keywords

    # New import (also works):
    from src.app.core.worker.tasks.keyword_extraction import score_keywords
"""

# Import from modular components
from .ai_service import KeywordAIService
from .competitor_analysis import calculate_competitor_usage_and_gap
from .core import extract_keywords_from_content
from .enrichment import (
    get_keyword_data_from_google_ads,
    get_keyword_data_from_semrush,
    get_keyword_embeddings,
    get_keyword_intents,
    get_keywords_to_process,
    get_related_keywords_semrush,
)
from .graph_workflow import (
    extract_keywords,
    process_keyword_extraction_for_graph,
    process_keyword_extraction_for_graph_brief,
)
from .keyword_sources import (
    generate_keywords_from_seed,
    get_google_ads_keywords,
    get_google_autocomplete_suggestions,
)
from .orchestration import (
    add_manual_keywords_for_focus_keyword,
    populate_keyword_data,
)
from .scoring import (
    KeywordScoringResult,
    KeywordScoringRow,
    calculate_opportunity,
    calculate_rankability,
    calculate_strategic_fit,
    compute_scores,
    difficulty_norm,
    gap_flag,
    intent_match,
    normalize_weights,
    score_keywords,
    volume_norm,
)
from .snapshot_processing import extract_keywords_from_snapshot, extract_keywords_from_snippets
from .storage import store_keywords_in_database

# Re-export all public APIs for backward compatibility
__all__ = [
    # Classes
    "KeywordAIService",
    "KeywordScoringRow",
    "KeywordScoringResult",
    # Core functions
    "extract_keywords_from_content",
    # Storage functions
    "store_keywords_in_database",
    # Scoring functions
    "calculate_rankability",
    "calculate_opportunity",
    "calculate_strategic_fit",
    "normalize_weights",
    "intent_match",
    "volume_norm",
    "difficulty_norm",
    "gap_flag",
    "compute_scores",
    "score_keywords",
    # Snapshot processing
    "extract_keywords_from_snapshot",
    "extract_keywords_from_snippets",
    # Competitor analysis
    "calculate_competitor_usage_and_gap",
    # Enrichment functions
    "get_keywords_to_process",
    "get_keyword_embeddings",
    "get_keyword_data_from_google_ads",
    "get_keyword_data_from_semrush",
    "get_related_keywords_semrush",
    "get_keyword_intents",
    # Keyword source functions
    "get_google_autocomplete_suggestions",
    "get_google_ads_keywords",
    "generate_keywords_from_seed",
    # Orchestration functions
    "populate_keyword_data",
    "add_manual_keywords_for_focus_keyword",
    # Graph workflow functions
    "process_keyword_extraction_for_graph",
    "process_keyword_extraction_for_graph_brief",
    "extract_keywords",
]
