# Unified Page Analysis Module

This module provides a unified approach to analyzing both tracked pages and competitor pages.

## Overview

The `unified_page_analysis.py` module merges and streamlines functionality that was previously separated in:

- `content_analyzer_tasks.py`
- `page_analysis_tasks.py`

## Key Benefits

1. **Eliminates Code Duplication**: Both tracked pages and competitor pages use the same underlying HTML analysis logic.
1. **Consistent Analysis**: Ensures that all pages are analyzed using the exact same methods and metrics.
1. **Simplified Maintenance**: Having a single module to maintain reduces the chances of implementation differences.
1. **Combined Functionality**: Combines heading extraction and content analysis into a single workflow.

## Key Functions

- `process_unified_content_analysis_for_graph`: Main entry point for graph-based brief processing
- `analyze_content_for_brief`: Processes all tracked and competitor pages for a brief, using the unified `analyze_snapshot` function
- `analyze_snapshot`: Analyzes a single snapshot regardless of type (tracked or competitor) and extracts headings in one operation
- `analyze_page_content`: Core analysis function that analyzes HTML content

## Implementation Design

The implementation follows a layered approach:

1. `process_unified_content_analysis_for_graph` - Entry point called by the orchestrator
1. `analyze_content_for_brief` - Processes multiple pages for a brief, calling `analyze_snapshot` for each page
1. `analyze_snapshot` - Unified function that handles both content analysis and heading extraction for a single page
1. `analyze_page_content` - Low-level function that performs the actual content analysis logic

This hierarchical structure ensures:

- Proper progress tracking at the brief level
- Unified handling of both tracked pages and competitor pages
- Single transaction per page for both content analysis and heading extraction

## ContentAnalyzer Class

The `ContentAnalyzer` class performs the in-depth analysis of web pages, including:

- Structured data extraction (Schema.org)
- FAQ identification
- Link analysis (internal/external)
- Image analysis
- CTA (Call-to-Action) detection
- Table analysis
- Heading structure analysis

## How to Use

The main function to use is `process_unified_content_analysis_for_graph`. It can be called with:

```python
result = await process_unified_content_analysis_for_graph(redis, brief_id)
```

## Integration with Graph Orchestrator

The graph orchestrator uses this unified module instead of separate functions, simplifying the workflow:

```python
task_graph.add_task("content_analysis", process_unified_content_analysis_for_graph, redis, brief_id)
```
