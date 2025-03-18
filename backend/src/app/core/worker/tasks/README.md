# Task Orchestration System

This directory contains the task orchestration system for the AI Marketing Suite. It includes both the original sequential task chain approach and the new graph-based approach.

## Overview

The task orchestration system is responsible for processing briefs by executing a series of tasks in the correct order. The system has been redesigned to use a graph-based approach that allows for better parallelization and dependency management.

## Task Chain vs. Task Graph

### Sequential Task Chain (Original)

The original approach uses a sequential task chain where tasks are executed one after another in a predefined order. This approach is simple but has limitations:

- Tasks are executed sequentially, even if some could run in parallel
- Long-running tasks block the entire chain
- Difficult to handle complex dependencies
- Prone to deadlocks when tasks depend on each other

The sequential approach is implemented in `orchestrator.py`.

### Graph-Based Task Orchestration (New)

The new approach uses a directed acyclic graph (DAG) to represent task dependencies. This approach has several advantages:

- Tasks can run in parallel when they don't depend on each other
- Better handling of complex dependencies
- Reduced risk of deadlocks
- More efficient use of resources
- Easier to visualize and understand the workflow

The graph-based approach is implemented in `graph_orchestrator.py`.

## How to Use

### Sequential Approach (Legacy)

To process a brief using the sequential approach:

```python
# Enqueue a job to process a brief using the sequential approach
job = await redis.enqueue_job(
    "process_brief",
    brief_id,
    _queue_name=queue_name,
    _job_id=f"brief_{brief_id}"
)
```

### Graph-Based Approach (Recommended)

To process a brief using the graph-based approach:

```python
# Enqueue a job to process a brief using the graph-based approach
job = await redis.enqueue_job(
    "process_brief_with_graph",
    brief_id,
    _queue_name=queue_name,
    _job_id=f"brief_graph_{brief_id}"
)
```

## Testing

You can test the graph-based orchestrator using the provided script:

```bash
python -m src.scripts.test_graph_orchestrator <brief_id>
```

This script will enqueue a job to process the specified brief using the graph-based approach and monitor its progress.

## Running the Worker

To run a worker that supports both approaches:

```bash
python -m src.scripts.run_worker
```

To run a worker that only supports the graph-based approach:

```bash
python -m src.scripts.run_graph_worker
```

## Task Definitions

The following tasks are available:

- `attach_missing_sections`: Attach missing section templates to a brief
- `tracked_page_scrape`: Scrape a tracked page and create a snapshot
- `serp_api_search`: Perform a SERP API search for a brief
- `competitor_page_scrape`: Scrape a competitor page and create a snapshot
- `analyze_competitor_content`: Analyze the content of a competitor snapshot
- `extract_keywords`: Extract keywords for a brief
- `calculate_competitor_usage_and_gap`: Calculate competitor usage and gap for keywords
- `score_keywords`: Score keywords based on various factors
- `analyze_and_create_keyword_placements`: Analyze and create keyword placements
- `fetch_page_performance`: Fetch page performance metrics
- `analyze_page_snapshot`: Analyze a page snapshot
- `generate_tracked_page_ai_insights`: Generate AI insights for a tracked page
- `generate_competitor_ai_insights`: Generate AI insights for a competitor
- `generate_performance_metrics_insights`: Generate AI insights for performance metrics

## Task Dependencies

In the graph-based approach, task dependencies are defined explicitly:

- `competitor_scraping` depends on `serp_search`
- `content_analysis` depends on `competitor_scraping` and `tracked_pages`
- `keyword_extraction` depends on `content_analysis`
- `competitor_usage` depends on `keyword_extraction`
- `keyword_scoring` depends on `competitor_usage`
- `keyword_placement` depends on `keyword_scoring`
- `ai_insights` depends on `keyword_placement`

## Database Optimizations

The new approach also includes database optimizations to reduce contention and improve performance:

- Optimized transaction patterns that release locks early
- Batch operations for better performance
- Retry logic for transient errors
- Distributed locking to prevent concurrent access to the same resource

These optimizations are implemented in `src/app/core/utils/db_optimization.py`.

## Monitoring

The task graph provides better monitoring capabilities:

- Task status is stored in Redis for easy querying
- Progress tracking is more granular
- Errors are tracked per task
- Task dependencies are explicitly defined and can be visualized

## Migration

The system supports both approaches to allow for a gradual migration. You can use either approach depending on your needs, but the graph-based approach is recommended for new development.