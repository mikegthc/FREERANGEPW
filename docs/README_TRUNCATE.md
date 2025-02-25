# Brief Data Reset Script

This script allows you to reset all data related to briefs without deleting the briefs themselves. This is useful for reprocessing briefs with a clean slate.

## Usage

### Reset All Brief-Related Data

To truncate all tables related to briefs (keeping the briefs themselves):

```bash
cd backend
poetry run python truncate_brief_related_tables.py
```

This will:
1. Truncate all related tables (snapshots, keywords, competitors, etc.)
2. Reset all sequence counters
3. Set all briefs to "draft" status
4. Clear all brief metadata

### Reset Data for a Specific Brief

To reset data for a specific brief only:

```bash
cd backend
poetry run python truncate_brief_related_tables.py 23
```

Replace `23` with the ID of the brief you want to reset.

## What Gets Reset

The script resets the following data:

- Brief keywords
- Brief sections
- Page snapshots and headings
- Competitor pages, snapshots, and headings
- SERP queries and entries
- Performance metrics
- Placements

## Reprocessing a Brief

After running the truncate script, you can reprocess a brief using the included `enqueue_brief_job.py` script:

```bash
cd backend
poetry run python enqueue_brief_job.py 23
```

Replace `23` with the ID of the brief you want to reprocess.

This script will:
1. Connect to Redis
2. Create a unique job ID
3. Enqueue a `process_brief` job for the specified brief ID
4. Display the job ID and confirmation message

## Complete Workflow Example

To reset and reprocess a brief (e.g., brief ID 23):

```bash
cd backend
# Reset the brief data
poetry run python truncate_brief_related_tables.py 23

# Enqueue a job to reprocess the brief
poetry run python enqueue_brief_job.py 23
```

## Monitoring

You can monitor the job progress by:

1. Checking the worker logs
2. Checking the brief status in the database
3. Using the API endpoints to check the brief status 