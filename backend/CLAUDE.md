# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is the backend for "AI Marketing Suite" - an AI-powered SEO briefing and content analysis platform. Built with FastAPI, it provides multi-tenant SEO analysis workflows with background task processing.

## Rules to Follow When Creating New Code

- always add type annotation
- follow the linter rules defined in pyproject.toml
- while writing tests use pytest parametrize
- do not duplicate fixtures
- avoid from vague checks and repeating tests

## Development Commands

```bash
# Install dependencies
uv sync

# Run the API server (from root folder)
export PYTHONPATH=./src && uvicorn src.app.main:app --reload

# Run the ARQ worker (background tasks)
arq src.app.core.worker.settings.WorkerSettings --watch ./src --verbose

# Run all tests
pytest

# Run specific test markers
pytest -m "not slow"     # Skip slow tests
pytest -m "unit"         # Unit tests only
pytest -m "api"          # API tests only
pytest -m "integration"  # Integration tests

# Run single test file
pytest tests/test_auth.py

# Run with coverage
pytest --cov=src --cov-report=html tests/

# Linting and formatting
ruff check src/
ruff format src/
mypy src/

# Database migrations (run from src folder)
alembic revision --autogenerate -m "description"
alembic upgrade head
```

## Architecture

### Core Structure

```
src/app/
├── main.py              # FastAPI app setup, middleware, lifespan
├── api/v1/              # API endpoints organized by domain
├── core/
│   ├── config.py        # Settings (env-based configuration)
│   ├── db/              # Database setup, session management
│   ├── security.py      # JWT token handling
│   ├── worker/          # ARQ worker and task definitions
│   └── utils/           # Shared utilities
├── crud/                # Database operations (repository pattern)
├── models/              # SQLAlchemy ORM models
├── schemas/             # Pydantic request/response schemas
└── services/            # External API integrations
```

### Key Patterns

**Polymorphic Documents**: The `Document` model uses SQLAlchemy single-table inheritance with discriminator field `type`. Subclasses include `Brief`, `CompetitorAnalysis`, and `KeywordAnalysis`. All share common fields but have type-specific behavior.

**Graph-Based Task Orchestration**: Long-running workflows use `TaskGraph` (`src/app/core/utils/task_graph.py`) for dependency-aware parallel execution. The orchestrator (`src/app/core/worker/tasks/graph_orchestrator.py`) manages SEO analysis pipelines with core tasks (tracked_pages → serp_search → competitor_scraping → content_analysis → keyword_extraction → ai_insights) and background tasks.

**Multi-Tenancy**: All user data is scoped by `tenant_id`. The `TenantUser` relationship manages user-tenant associations. Use `get_current_tenant_user()` dependency for tenant-scoped operations.

**Soft Deletes**: All models inherit from `Base` which includes `is_deleted` flag. CRUD operations filter soft-deleted records by default.

### API Routes (under `/api/v1`)

**Authentication & User Management:**

- `POST /login` - Login with username/password, returns JWT access + refresh tokens
- `POST /login/access-token` - Get new access token
- `POST /login/refresh-token` - Refresh access token using refresh token cookie
- `POST /logout` - Logout (blacklist token)
- `GET /auth/allianz` - Initiate Allianz OAuth flow
- `GET /auth/callback` - OAuth callback handler
- `POST /users` - Create user (superuser only)
- `GET /users` - List all users (superuser only)
- `GET /users/me` - Get current user profile
- `GET /users/{username}` - Get user by username
- `PUT /users/{username}` - Update user
- `DELETE /users/{username}` - Delete user

**SEO Projects:**

- `GET /seo/projects` - List projects
- `POST /seo/projects` - Create project
- `GET /seo/projects/{project_id}` - Get project details
- `PUT /seo/projects/{project_id}` - Update project
- `DELETE /seo/projects/{project_id}` - Delete project

**SEO Briefs:** (Main document type for SEO analysis)

- `GET /seo/briefs` - List briefs with filtering/pagination
- `POST /seo/briefs` - Create brief
- `GET /seo/briefs/{brief_id}` - Get brief details
- `PUT /seo/briefs/{brief_id}` - Update brief
- `DELETE /seo/briefs/{brief_id}` - Delete brief
- `POST /seo/briefs/{brief_id}/process` - Trigger brief processing workflow
- `GET /seo/briefs/{brief_id}/processing-status` - Get processing progress
- `GET /seo/briefs/{brief_id}/metadata` - Get brief metadata
- `PUT /seo/briefs/{brief_id}/metadata` - Update brief metadata
- `GET /seo/briefs/{brief_id}/overview` - Get brief overview (keywords, competitors, sections)
- `GET /seo/briefs/{brief_id}/performance` - Get brief performance metrics
- `GET /seo/briefs/{brief_id}/keyword_analysis` - Get keyword analysis data
- `POST /seo/briefs/{brief_id}/ai_insights` - Generate AI insights for brief
- `GET /seo/briefs/{brief_id}/competitor_analysis` - Get competitor analysis
- `GET /seo/briefs/{brief_id}/seo_structure` - Get SEO structure (headings, sections)
- `GET /seo/briefs/{brief_id}/content_analysis` - Get content analysis
- `PUT /seo/briefs/{brief_id}/section_text` - Update section text
- `PUT /seo/briefs/{brief_id}/section_display` - Update section display order
- `PUT /seo/briefs/{brief_id}/section_heading` - Update section heading
- `POST /seo/briefs/{brief_id}/keyword_placements` - Add keyword placement
- `DELETE /seo/briefs/keyword_placements/{placement_id}` - Remove keyword placement
- `POST /seo/briefs/{brief_id}/recalculate_placements` - Recalculate all keyword placements
- `POST /seo/briefs/{brief_id}/attach_missing_sections` - Auto-attach missing sections
- `POST /seo/briefs/{brief_id}/refresh_performance` - Refresh performance data
- `POST /seo/briefs/{brief_id}/process-section/{section_name}` - Process specific section
- `PUT /seo/briefs/{brief_id}/addKeywords` - Add keywords to brief
- `GET /seo/briefs/{brief_id}/keyword_reasoning/{brief_keyword_id}` - Get keyword reasoning
- `POST /seo/briefs/{brief_id}/generate_keyword_reasoning/{brief_keyword_id}` - Generate keyword reasoning
- `GET /seo/briefs/{brief_id}/competitor-pages` - Get competitor pages (nested in competitor_analysis.py)

**Keywords:** (Brief-scoped keywords)

- `GET /seo/keywords` - List keywords for brief
- `POST /seo/keywords/statuses` - Bulk get keyword statuses
- `GET /seo/keywords/{brief_keyword_id}` - Get keyword details
- `PUT /seo/keywords/{brief_keyword_id}` - Update keyword
- `PUT /seo/keywords/{brief_id}/batch` - Batch update keywords
- `DELETE /seo/keywords/{brief_keyword_id}` - Delete keyword

**Keyword Analysis:** (Standalone document type for keyword research)

- `POST /seo/keyword-analyses` - Create keyword analysis
- `GET /seo/keyword-analyses/{keyword_analysis_id}` - Get keyword analysis
- `PUT /seo/keyword-analyses/{keyword_analysis_id}` - Update keyword analysis
- `GET /seo/keyword-analyses/{keyword_analysis_id}/keywords` - Get analyzed keywords
- `GET /seo/keyword-analyses/{keyword_analysis_id}/serp` - Get SERP results
- `POST /seo/keyword-analyses/{keyword_analysis_id}/select_competitors` - Select competitors
- `POST /seo/keyword-analyses/{keyword_analysis_id}/process` - Process keyword analysis
- `GET /seo/keyword-analyses/{keyword_analysis_id}/processing-status` - Get processing status
- `DELETE /seo/keyword-analyses/{keyword_analysis_id}` - Delete keyword analysis

**Competitor Analysis:** (Standalone document type for competitor research)

- `POST /seo/competitor-analyses` - Create competitor analysis
- `GET /seo/competitor-analyses/{competitor_analysis_id}` - Get competitor analysis
- `PUT /seo/competitor-analyses/{competitor_analysis_id}` - Update competitor analysis
- `GET /seo/competitor-analyses/{competitor_analysis_id}/serp` - Get SERP results
- `POST /seo/competitor-analyses/{competitor_analysis_id}/select_competitors` - Select competitors
- `POST /seo/competitor-analyses/{competitor_analysis_id}/process` - Process competitor analysis
- `GET /seo/competitor-analyses/{competitor_analysis_id}/processing-status` - Get processing status
- `DELETE /seo/competitor-analyses/{competitor_analysis_id}` - Delete competitor analysis
- `GET /seo/competitor-analyses/{competitor_analysis_id}/competitor-pages` - Get competitor pages

**Content Optimization:** (Document type for optimizing existing content)

- `GET /seo/content-optimizations` - List content optimizations
- `POST /seo/content-optimizations` - Create content optimization
- `GET /seo/content-optimizations/by-url` - Find content optimization by URL
- `GET /seo/content-optimizations/by-project/{project_id}` - List by project
- `GET /seo/content-optimizations/{content_optimization_id}` - Get content optimization
- `PUT /seo/content-optimizations/{content_optimization_id}` - Update content optimization
- `DELETE /seo/content-optimizations/{content_optimization_id}` - Delete content optimization
- `GET /seo/content-optimizations/{content_optimization_id}/metadata` - Get page metadata
- `PUT /seo/content-optimizations/{content_optimization_id}/metadata` - Update page metadata
- `POST /seo/content-optimizations/{content_optimization_id}/scrape` - Scrape page content
- `GET /seo/content-optimizations/{content_optimization_id}/page_contents` - List page content sections
- `POST /seo/content-optimizations/{content_optimization_id}/page_contents` - Create page content
- `GET /seo/content-optimizations/{content_optimization_id}/page_contents/{page_content_id}` - Get page content
- `PUT /seo/content-optimizations/{content_optimization_id}/page_contents/{page_content_id}` - Update page content
- `DELETE /seo/content-optimizations/{content_optimization_id}/page_contents/{page_content_id}` - Delete page content
- `POST /seo/content-optimizations/{content_optimization_id}/analyze` - Analyze content
- `POST /seo/content-optimizations/{content_optimization_id}/ai-suggestions` - Get AI suggestions
- `POST /seo/content-optimizations/{content_optimization_id}/extract-keywords` - Extract keywords
- `POST /seo/content-optimizations/{content_optimization_id}/calculate-score` - Calculate optimization score
- `POST /seo/content-optimizations/{content_optimization_id}/page_contents/{page_content_id}/rewrite` - AI rewrite single section
- `POST /seo/content-optimizations/{content_optimization_id}/page_contents/rewrite-multi` - AI rewrite multiple sections
- `POST /seo/content-optimizations/{content_optimization_id}/metadata/rewrite` - AI rewrite metadata
- `POST /seo/content-optimizations/{content_optimization_id}/page_contents/{page_content_id}/generate` - Generate content from scratch
- `GET /seo/content-optimizations/{content_optimization_id}/keyword_reasoning/{brief_keyword_id}` - Get keyword reasoning
- `POST /seo/content-optimizations/{content_optimization_id}/generate_keyword_reasoning/{brief_keyword_id}` - Generate keyword reasoning
- `GET /seo/content-optimizations/{content_optimization_id}/ai_headlines` - Get AI-generated headlines
- `POST /seo/content-optimizations/{content_optimization_id}/generate_headlines` - Generate AI headlines
- `POST /seo/content-optimizations/{content_optimization_id}/share` - Share with users
- `GET /seo/content-optimizations/{content_optimization_id}/shared_to` - Get shared users

**Tracked Pages:** (Monitor page performance over time)

- `GET /seo/tracked-pages` - List tracked pages
- `POST /seo/tracked-pages` - Create tracked page
- `GET /seo/tracked-pages/{page_id}` - Get tracked page
- `PUT /seo/tracked-pages/{page_id}` - Update tracked page
- `DELETE /seo/tracked-pages/{page_id}` - Delete tracked page
- `POST /seo/tracked-pages/{page_id}/snapshots` - Create snapshot
- `PUT /seo/tracked-pages/{page_id}/ai_insights` - Update AI insights
- `GET /seo/tracked-pages/{page_id}/ai_insights` - Get AI insights

**Multi-Tenancy:**

- `GET /seo/tenants` - List tenants (superuser only)
- `POST /seo/tenants` - Create tenant (superuser only)
- `GET /seo/tenants/{tenant_id}` - Get tenant
- `PUT /seo/tenants/{tenant_id}` - Update tenant
- `DELETE /seo/tenants/{tenant_id}` - Delete tenant
- `POST /seo/tenant-users` - Add user to tenant
- `GET /seo/tenant-users` - List user's tenants

**Background Tasks & Monitoring:**

- `GET /tasks/info/{task_id}` - Get background task status/result
- `GET /metrics` - Prometheus metrics endpoint
- `GET /performance/{brief_id}` - Get brief performance data
- `GET /version` - Get API version
- `GET /serp_queries/by_brief/{brief_id}` - Get SERP queries for brief
- `POST /serp_queries` - Create SERP query

### Background Tasks

All background tasks are registered in `WorkerSettings.functions` in `src/app/core/worker/settings.py`. Tasks are executed by ARQ workers.

**Workflow Orchestrators:** (Main entry points for document processing)

- `process_brief_with_graph` - Full brief analysis workflow using TaskGraph
- `process_keyword_analysis_with_graph` - Standalone keyword analysis workflow
- `process_competitor_analysis_with_graph` - Standalone competitor analysis workflow

**SERP & Search Tasks:**

- `serp_api_search` - Fetch search results via SerpAPI

**Web Scraping & Content Analysis:**

- `competitor_page_scrape` - Scrape competitor page HTML and metadata
- `tracked_page_scrape` - Scrape tracked page for monitoring
- `analyze_snapshot` - Unified page analysis (content + headings extraction)
- `analyze_competitor_content` - Analyze competitor page content
- `process_unified_content_analysis_for_graph` - Graph-orchestrated content analysis

**Keyword Extraction & Scoring:**

- `extract_keywords` - Extract keywords from document text
- `extract_keywords_from_snapshot` - Extract keywords from page snapshot
- `get_google_ads_keywords` - Fetch Google Ads keyword suggestions
- `calculate_competitor_usage_and_gap` - Analyze competitor keyword usage and gaps
- `score_keywords` - Calculate keyword scores based on metrics

**Keyword Placement:**

- `process_keyword_placement_for_graph` - Analyze keyword placement opportunities in content

**Performance & Insights:**

- `fetch_page_performance` - Fetch Google Search Console performance data
- `generate_tracked_page_ai_insights` - Generate AI insights for tracked pages
- `generate_performance_metrics_insights` - Generate insights from performance metrics
- `generate_competitor_ai_insights` - Generate AI insights for competitor pages

**Task Modules:** (`src/app/core/worker/tasks/`)

- `graph_orchestrator.py` - DAG-based workflow orchestration with dependency management
- `keyword_extraction_tasks.py` - Keyword extraction, Semrush data, Google Ads, scoring
- `competitor_tasks.py` - Competitor scraping and analysis
- `serp_tasks.py` - SERP API integration
- `tracked_page_tasks.py` - Tracked page monitoring
- `brief_tasks.py` - Brief-specific operations
- `insights_tasks.py` - AI insight generation and keyword placement
- `performance_tasks.py` - Performance metrics fetching and insights
- `unified_page_analysis.py` - Unified content and heading analysis
- `document_tasks_generic.py` - Generic document processing utilities

**To add new background tasks:**

1. Define async function in appropriate module (e.g., `src/app/core/worker/tasks/my_tasks.py`)
1. Import function in `src/app/core/worker/settings.py`
1. Add to `WorkerSettings.functions` list
1. Enqueue via: `await arq_pool.enqueue_job("function_name", arg1, arg2, ...)`
1. Check status via: `GET /api/v1/tasks/info/{task_id}`

### External Services

Services in `src/app/services/`:

- `ai_service.py` - OpenAI/Azure OpenAI with circuit breaker
- `semrush_service.py` - Semrush keyword data
- `serp_service.py` - SerpAPI search results
- `firecrawl.py` - Web scraping
- `google_ads_service.py` - Google Ads API
- `rag_service.py` - AWS Bedrock RAG

### Database

- PostgreSQL with async SQLAlchemy (asyncpg driver)
- Alembic for migrations (config in `src/alembic.ini`)
- Connection pooling: 20 connections, 40 max overflow
- Models in `src/app/models/` - main domain models in `seo.py`

**Important**: New models must be imported in `src/app/models/__init__.py` for Alembic to detect them.

### Environment Configuration

Configuration via `.env` file in `src/` directory. Key settings:

- `POSTGRES_*` - Database connection
- `REDIS_QUEUE_*` / `REDIS_CACHE_*` - Redis connections
- `SECRET_KEY`, `ALGORITHM` - JWT settings
- `OPENAI_API_KEY` or `AZURE_OPENAI_*` - AI service
- `SERP_API_KEY`, `SEMRUSH_API_KEY` - SEO APIs
- `ENVIRONMENT` - `local`/`staging`/`production` (controls docs visibility)

### Testing

Tests in `tests/` directory with pytest. Key fixtures in `conftest.py`:

- `db_session` - Async database session (transaction rollback per test)
- `client` - FastAPI TestClient
- `authenticated_client` - Client with auth headers

Factory functions in `tests/utils/factories.py` for test data creation.

## Testing with Pytest

### Assertion Rules

- don't use vague checks, be pricise
- use freezgun to mock date, datetime objects
- don't duplicate fixtures, use existing ones

FORBIDDEN assertions:

- `assert x is not None`
- `assert x` (bare truthy)
- `assert len(x) > 0`
- `isinstance()` alone

REQUIRED - always assert exact values:

```python
assert result == {"id": 1, "name": "Alice"}
assert items == ["a", "b", "c"]
assert score == pytest.approx(3.14, rel=1e-2)
```

### Test Naming

`test_<function>_<scenario>_<outcome>`

```python
def test_parse_config_missing_key_raises_keyerror():
    pass
```

### Structure

Use Arrange-Act-Assert. One behavior per test.

### Required Coverage

- Happy path: exact expected outputs
- Edge cases: empty, boundaries, single element
- Errors: `pytest.raises(SpecificError, match="message")`

### Patterns

Parametrize multiple cases:

```python
@pytest.mark.parametrize("inp,exp", [(0, "zero"), (1, "one")])
def test_num_to_word(inp, exp):
    assert num_to_word(inp) == exp
```

Fixtures for shared setup:

```python
@pytest.fixture
def user():
    return User("Alice", 30)
```

Exceptions with message check:

```python
with pytest.raises(ValueError, match="cannot be zero"):
    divide(1, 0)
```

### Example

❌ Bad:

```python
def test_get_user():
    assert get_user(1) is not None
```

✅ Good:

```python
def test_get_user_valid_id_returns_details():
    assert get_user(1) == {"id": 1, "name": "Alice", "active": True}


def test_get_user_invalid_id_raises():
    with pytest.raises(UserNotFoundError, match="0 not found"):
        get_user(0)
```
