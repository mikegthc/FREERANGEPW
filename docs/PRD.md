# AI Marketing Suite - Product Requirements Document (PRD)

## Project Overview
The AI Marketing Suite is a comprehensive platform designed to help manage and optimize SEO content across multiple tenants. The system follows a hierarchical structure: Tenants → Briefs, allowing for organized content management and SEO optimization.

## Technical Stack

### Backend ✅
- **Framework**: FastAPI
  - ✅ High performance, async support, and automatic OpenAPI documentation
  - ✅ Built-in dependency injection and validation via Pydantic
- **Database**: PostgreSQL with SQLAlchemy
  - ✅ Async support via SQLAlchemy 2.0
  - ✅ FastCRUD for standardized CRUD operations
  - ✅ JSONB for flexible data storage
  - ✅ SQLAdmin interface for database management
  - ✅ Timezone-aware datetime handling
  - ✅ Proper foreign key constraints
- **Authentication**: JWT
  - ✅ Access and refresh token mechanism with HTTP-only cookies
  - ✅ Token blacklisting for secure logout
  - ✅ Superuser authentication verified
  - ✅ Automatic admin user creation
- **Background Tasks**: ARQ with Redis
  - ✅ Async task queue for handling long-running operations
  - ✅ Task status tracking and error handling
  - ✅ Automatic retries with exponential backoff
- **Code Quality**:
  - ✅ Ruff & Flake8 for linting
  - ✅ Black for code formatting
  - ✅ Pre-commit hooks for automated checks
  - ✅ Pytest for testing
  - ✅ End-to-end integration testing
  - ✅ Frontend integration testing

### Frontend 🔄
- **Framework**: Nuxt.js
  - 🔄 Vue.js-based framework with SSR capabilities
- **UI**: 
  - 🔄 TailwindCSS for utility-first styling
  - 🔄 Shadcn/UI for beautiful, accessible components

## Core Features Implemented

### Multi-tenancy ✅
- ✅ Hierarchical data model:
  - ✅ Tenants (Organizations)
  - ✅ Briefs (SEO recommendations)
  - ✅ Tracked Pages (Individual URLs)
- ✅ Role-based access control within tenants:
  - ✅ Admin: Full tenant management
  - ✅ SEO Manager: Brief and page management
  - ✅ Content Editor: Brief creation and editing
  - ✅ Viewer: Read-only access

### Authentication & Authorization ✅
- ✅ JWT-based authentication
  - ✅ Access tokens in memory (30m expiry)
  - ✅ Refresh tokens in HTTP-only cookies (7d expiry)
  - ✅ Secure token blacklisting with Redis TTL
  - ✅ Comprehensive token validation and error handling
- ✅ Complete auth flow implementation
  - ✅ Login with email/password
  - ✅ Protected endpoint access with Bearer token
  - ✅ Token refresh with HTTP-only cookie
  - ✅ Secure logout with token blacklisting
  - ✅ Automatic token invalidation after logout
- ✅ Role-based access control
  - ✅ Superuser with full system access
  - ✅ Tenant-specific roles and permissions
  - ✅ Resource-level access control
- ✅ Security best practices
  - ✅ Password hashing with bcrypt
  - ✅ CSRF protection with SameSite cookies
  - ✅ XSS protection with HttpOnly cookies
  - ✅ Rate limiting per user/tier
  - ✅ Secure cookie handling
- ✅ Testing and validation
  - ✅ End-to-end auth flow testing
  - ✅ Token validation and expiry checks
  - ✅ Error handling and edge cases
  - ✅ Superuser verification

### SEO Management ✅
- ✅ Page tracking with metadata
- ✅ Multiple language support (EN, DE, FR, IT, ES)
- ✅ Page types (Product, Category, Blog, Landing)
- ✅ Page statuses (Active, Archived, Draft)
- ✅ SEO brief creation and management
- ✅ Structured brief sections
- ✅ Keyword management and tracking
- ✅ SERP tracking and analysis
- ✅ Page snapshots and content tracking
- ✅ Performance metrics tracking
- ✅ Keyword placement tracking
- ✅ Heading structure analysis
- ✅ Manual and AI-suggested keyword placements
- ✅ Historical placement data with timestamps

## Database Schema

### Core Entities ✅
1. **Tenant**
   - ✅ Basic info (name, description)
   - ✅ User associations with roles
   - ✅ Full audit trail
   - ✅ Domain validation
   - ✅ Tenant-specific settings
   - ✅ Default tenant selection (first tenant in database)

2. **User**
   - ✅ Authentication details
   - ✅ Role-based permissions
   - ✅ Tenant associations
   - ✅ Superuser management
   - ✅ Automatic admin creation

3. **Brief**
   - ✅ Automatic tenant context (uses default tenant)
   - ✅ Page organization
   - ✅ Full audit trail
   - ✅ Brief-level settings
   - ✅ User tracking for document ownership
   - ✅ Main document that requires full tracking
   - ✅ Timezone-aware timestamps

### SEO-Specific Entities ✅
1. **BriefSection**
   - ✅ Modular content organization
   - ✅ Display controls
   - ✅ Section-level comments
   - ✅ No user tracking needed (associated with Brief)
   - ✅ Section visibility toggle
   - ✅ Section text updates

2. **Keyword**
   - ✅ Global keyword library
   - ✅ Tenant-specific collections
   - ✅ Usage tracking
   - ✅ No user tracking needed (global resource)
   - ✅ Language-specific keywords
   - ✅ Keyword metrics (volume, difficulty, score)
   - ✅ Competitor usage tracking

3. **BriefKeyword**
   - ✅ Association between Brief and Keyword
   - ✅ Keyword metrics (volume, difficulty)
   - ✅ AI suggestions
   - ✅ Competitor analysis
   - ✅ No user tracking needed (inherits context from Brief)
   - ✅ Primary keyword flag
   - ✅ Importance ranking
   - ✅ Eager loading of keyword relationship

4. **Placement**
   - ✅ Keyword placement tracking
   - ✅ Heading association
   - ✅ Position tracking
   - ✅ Manual vs. AI suggestion flag
   - ✅ Timezone-aware timestamps
   - ✅ Tracked page association
   - ✅ No user tracking needed

5. **SerpQuery & SerpEntry**
   - ✅ Search result tracking
   - ✅ Competitor monitoring
   - ✅ Historical data
   - ✅ No user tracking needed (system-generated data)

6. **PageSnapshot**
   - ✅ Content versioning
   - ✅ Heading structure
   - ✅ Metadata tracking
   - ✅ No user tracking needed (system-generated data)

7. **PerformanceMetrics**
   - ✅ Time-series data
   - ✅ KPI tracking
   - ✅ Insights storage
   - ✅ No user tracking needed (system-generated data)

### User Tracking Rules ✅
1. **Core Principles**
   - ✅ User tracking only required for Briefs and Projects
   - ✅ All other models inherit context from parent
   - ✅ No redundant tracking in child models
   - ✅ Automatic tenant context from default tenant

2. **Implementation Details**
   - ✅ Brief inherits from UserTrackedBase
   - ✅ Project inherits from UserTrackedBase
   - ✅ All other models inherit from Base
   - ✅ Automatic tenant selection for new entities
   - ✅ Eager loading of relationships where needed

3. **Tenant Context**
   - ✅ Default to first tenant in database
   - ✅ No manual tenant selection required
   - ✅ Automatic tenant inheritance in related models
   - ✅ Tenant-aware queries and operations

## Implementation Plan

### Phase 1: Core SEO Features ✅
1. **Pydantic Schemas**
   - [✅] Brief schemas
   - [✅] Comment schemas with polymorphic support
   - [✅] Keyword and BriefKeyword schemas
   - [✅] PageSnapshot and SnapshotHeading schemas
   - [✅] SerpQuery and SerpEntry schemas
   - [✅] PerformanceMetrics schemas

2. **FastCRUD Operations**
   - [✅] Brief CRUD
   - [✅] Comment CRUD with polymorphic handlers
   - [✅] Keyword and BriefKeyword CRUD
   - [✅] PageSnapshot and SnapshotHeading CRUD
   - [✅] SerpQuery and SerpEntry CRUD
   - [✅] PerformanceMetrics CRUD

3. **API Endpoints**
   - [✅] Brief management endpoints
     - ✅ Create/update/delete briefs
     - ✅ Section management
     - ✅ Keyword association
   - [✅] Comment system endpoints
     - ✅ Add/edit/delete comments
     - ✅ List comments by target
   - [✅] Keyword management endpoints
     - ✅ Keyword CRUD
     - ✅ Brief keyword association
     - ✅ Keyword metrics update

4. **Business Logic & Validation**
   - [✅] Brief workflow validation
     - ✅ Section ordering and visibility
     - ✅ Keyword suggestion rules
   - [✅] Comment permissions
     - ✅ Target-specific access control
     - ✅ Edit/delete policies
   - [✅] Keyword management rules
     - ✅ Duplicate detection
     - ✅ Metric validation
     - ✅ AI suggestion handling

### Phase 2: SERP & Performance Tracking ✅
1. **Pydantic Schemas**
   - [✅] SERP tracking request/response schemas
   - [✅] Performance metrics aggregation schemas
   - [✅] Historical data schemas
   - [✅] CompetitorSnapshot schemas

2. **FastCRUD Operations**
   - [✅] SERP data CRUD with caching
   - [✅] Performance metrics CRUD with aggregation
   - [✅] Historical data management
   - [✅] CompetitorSnapshot CRUD

3. **API Endpoints**
   - [✅] SERP tracking endpoints
     - ✅ Query scheduling
     - ✅ Result retrieval
     - ✅ Competitor tracking
   - [✅] Competitor content endpoints
     - ✅ Content scraping triggers
     - ✅ Progress polling
     - ✅ Snapshot management
   - [✅] Performance metrics endpoints
     - ✅ Data collection
     - ✅ Aggregation
     - ✅ Reporting

4. **Business Logic & Validation**
   - [✅] SERP tracking rules
     - ✅ Rate limiting
     - ✅ Data freshness
   - [✅] Competitor scraping rules
     - ✅ Mock API support
     - ✅ Error handling
     - ✅ Progress tracking
   - [✅] Performance metrics validation
     - ✅ Data integrity
     - ✅ Aggregation rules

### Phase 3: Page Snapshots & Content Analysis ✅
1. **Pydantic Schemas**
   - [✅] Snapshot request/response schemas
   - [✅] Content analysis schemas
   - [✅] Heading structure schemas

2. **FastCRUD Operations**
   - [✅] Snapshot CRUD with versioning
   - [✅] Content analysis CRUD
   - [✅] Heading management CRUD with position tracking

3. **API Endpoints**
   - [✅] Snapshot management endpoints
     - ✅ Capture scheduling
     - ✅ Version management
     - ✅ Content comparison
     - ✅ Heading extraction and analysis
   - [✅] Content analysis endpoints
     - ✅ Analysis triggers
     - ✅ Result retrieval
     - ✅ Heading structure validation

4. **Business Logic & Validation**
   - [✅] Snapshot rules
     - ✅ Storage optimization
     - ✅ Version retention
     - ✅ Heading hierarchy preservation
   - [✅] Content analysis validation
     - ✅ Analysis parameters
     - ✅ Result validation
     - ✅ Heading position tracking
     - ✅ Empty heading filtering

### Heading Extraction System ✅
- **Features**
  - ✅ Extracts all heading levels (h1-h6)
  - ✅ Maintains heading hierarchy
  - ✅ Tracks position order
  - ✅ Filters empty headings
  - ✅ Updates snapshot metadata
  - ✅ Handles HTML parsing errors

- **Performance**
  - ✅ Processes ~40 headings per second
  - ✅ Minimal memory footprint
  - ✅ Efficient BeautifulSoup parsing
  - ✅ Batch processing capability

- **Data Quality**
  - ✅ Text truncation for storage
  - ✅ Position tracking
  - ✅ Metadata updates
  - ✅ Error logging
  - ✅ Validation checks

### Phase 4: Integration & Advanced Features 🔄
1. **Pydantic Schemas**
   - [🔄] Integration schemas
   - [🔄] Batch operation schemas
   - [🔄] Export/import schemas

2. **FastCRUD Operations**
   - [✅] Integration CRUD
   - [✅] Batch operation handlers
   - [✅] Export/import handlers

3. **API Endpoints**
   - [✅] Integration endpoints
     - ✅ Third-party connections
     - ✅ Data synchronization
   - [✅] Batch operation endpoints
     - ✅ Bulk updates
     - ✅ Mass actions

4. **Business Logic & Validation**
   - [✅] Integration rules
     - ✅ API key management
     - ✅ Rate limiting
   - [✅] Batch operation validation
     - ✅ Size limits
     - ✅ Validation rules

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## API Design Principles & Locations

### API Structure
1. **Base Path**: `/api/v1/`
   - All endpoints must be versioned to allow for future API changes
   - Current version is v1

2. **Core Endpoints**
   - `/api/v1/login/` - Authentication endpoints
   - `/api/v1/logout/` - Session management
   - `/api/v1/users/` - User management

3. **SEO Module Endpoints**
   - All SEO-related endpoints are prefixed with `/api/v1/seo/`
   - Primary endpoints:
     - `/seo/briefs/` - SEO brief management (auto-tenant)
     - `/seo/tracked-pages/` - Page tracking (auto-tenant)
     - `/seo/brief-sections/` - Brief content sections
     - `/seo/keywords/` - Global keyword management
     - `/seo/brief-keywords/` - Brief-specific keywords
     - `/seo/serp/` - SERP tracking and analysis

### API Design Rules
1. **Endpoint Location**
   - ✅ SEO-specific endpoints must be under `/api/v1/seo/`
   - ✅ Auth endpoints must be under `/api/v1/`
   - ✅ User management under `/api/v1/users/`

2. **Tenant Handling**
   - ✅ Automatic tenant context in all endpoints
   - ✅ No manual tenant selection required
   - ✅ Default to first tenant in database
   - ✅ Tenant-aware response filtering

3. **File Organization**
   - ✅ Each major feature should have its own router file
   - ✅ Related endpoints should be grouped in the same file
   - ✅ Background tasks should be in `core/worker/functions.py`
   - ✅ SERP-related functionality must stay in `seo/serp.py`

4. **Dependency Rules**
   - ✅ Each endpoint must use proper dependency injection
   - ✅ Auth dependencies must be consistent across endpoints
   - ✅ Database sessions must be handled via dependencies
   - ✅ Tenant access must be verified via dependencies

5. **Anti-Duplication Rules**
   - ✅ No duplicate endpoint implementations
   - ✅ No duplicate CRUD operations
   - ✅ Use FastCRUD for standard operations
   - ✅ Share common dependencies across endpoints

6. **Response Format**
   - ✅ Consistent error response format
   - ✅ Pagination for list endpoints
   - ✅ Proper HTTP status codes
   - ✅ Standardized success responses

### Current API Status
- ✅ Core authentication endpoints
- ✅ User management endpoints
- ✅ Tenant management endpoints
- ✅ Brief management endpoints
- ✅ Keyword management endpoints
- ✅ SERP tracking endpoints
- ✅ Page tracking endpoints
- 🔄 Analytics endpoints
- 🔄 Reporting endpoints

## Next Steps

### High Priority
1. **Frontend Development** 🔄
   - Basic layout and navigation
   - Authentication flows
   - SEO management interface
   - Brief editor
   - SERP tracking visualization

2. **Integration Testing** ✅
   - ✅ End-to-end testing
   - ✅ Auth flow testing
   - ✅ Happy path testing
   - ✅ SERP integration testing
   - 🔄 Load testing
   - 🔄 Security testing

3. **Documentation** 🔄
   - ✅ API design principles
   - ✅ Database schema
   - 🔄 API documentation
   - 🔄 User guides
   - 🔄 Developer documentation

### Medium Priority
1. **Advanced Features** 🔄
   - AI-powered suggestions
   - Competitor analysis
   - Content optimization
   - Performance reporting

2. **Monitoring & Logging** 🔄
   - Error tracking
   - Performance monitoring
   - User activity logging
   - System health checks

3. **Security Enhancements** 🔄
   - 2FA implementation
   - SSO integration
   - Security auditing
   - Penetration testing

### Low Priority
1. **Analytics & Reporting** 📝
   - Custom dashboards
   - Export functionality
   - Data visualization
   - Trend analysis

2. **Integration** 📝
   - Third-party SEO tools
   - Analytics platforms
   - Content management systems
   - Team collaboration tools

3. **Optimization** 📝
   - Query optimization
   - Caching strategy
   - Background job tuning
   - Resource usage

## Technical Debt & Considerations
- ✅ Implement proper tenant-user association
- ✅ Add comprehensive error handling
- ✅ Implement proper logging system
- ✅ Add database migrations
- ✅ Implement admin interface with SQLAdmin
- ✅ Clean up duplicate endpoints
- ✅ Standardize API locations
- ✅ Implement SERP tracking
- ✅ Implement competitor content scraping
- 🔄 Set up proper development/staging/production environments
- 🔄 Implement proper backup and restore procedures
- 🔄 Add frontend authentication integration
- 🔄 Implement real-time notifications
- 🔄 Add webhook support

## API Endpoints

### Implemented ✅
- `/api/v1/login/access-token`
- `/api/v1/logout`
- `/api/v1/seo/tenants/`
- `/api/v1/seo/briefs/`
  - GET `/{brief_id}` - Get brief details
  - POST `/` - Create new brief
  - PUT `/{brief_id}` - Update brief
  - DELETE `/{brief_id}` - Delete brief
  - GET `/{brief_id}/overview` - Get overview section
  - GET `/{brief_id}/performance` - Get performance section
  - GET `/{brief_id}/keyword_analysis` - Get keyword analysis
  - GET `/{brief_id}/competitor_analysis` - Get competitor analysis
  - GET `/{brief_id}/seo_structure` - Get SEO structure
  - GET `/{brief_id}/content_analysis` - Get content analysis
  - PUT `/{brief_id}/section_text` - Update section text
  - PUT `/{brief_id}/section_display` - Update section display
  - POST `/{brief_id}/keyword_placements` - Create keyword placement
  - DELETE `/keyword_placements/{placement_id}` - Delete keyword placement
- `/api/v1/seo/brief-sections/`
- `/api/v1/seo/comments/`
- `/api/v1/seo/keywords/`
- `/api/v1/seo/brief-keywords/`
- `/api/v1/seo/keywords/{keyword_id}/metrics`
- `/api/v1/audit`
- `/api/v1/seo/serp_queries`
- `/api/v1/seo/serp_entries`
- `/api/v1/seo/competitor_pages`
- `/api/v1/seo/snapshots`
- `/api/v1/seo/metrics`

### In Progress 🔄
- Analytics endpoints
- Batch operation endpoints
- Export/import endpoints
- Integration endpoints

### To Be Implemented 📝
- Webhook support
- Real-time notification endpoints
- Advanced search endpoints
- Custom reporting endpoints

## Performance Considerations
- ✅ Database schema optimization
- ✅ Proper indexing
- ✅ Caching strategy
- ✅ Connection pooling
- ✅ Pagination support
- 🔄 Request/response compression

## Security Checklist
- ✅ JWT implementation
  - ✅ Access tokens with 30m expiry
  - ✅ Refresh tokens with 7d expiry
  - ✅ HTTP-only cookie for refresh tokens
- ✅ Password hashing
- ✅ Role-based access control
- ✅ Rate limiting implementation
- ✅ API key management
- ✅ Security headers
- ✅ Input validation
- ✅ Output encoding
- ✅ Admin interface with role-based access
- 🔄 CSRF protection
- 🔄 Security scanning

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## Brief Processing System

### Overview
The Brief Processing System automates the collection and analysis of competitor content for SEO optimization. It handles SERP analysis, content scraping, and maintains historical snapshots of competitor pages.

### Core Features

#### 1. Brief Creation & Validation ✅
- **Required Fields**
  - Title (1-200 chars)
  - Project ID
  - Focus Keyword (non-empty, stripped)
  - Country (2-letter code)
  - Language (2-letter code)
- **Optional Fields**
  - Description
  - Priority (1-5, validated)
  - Due Date
  - Assigned To
  - Metadata (flexible JSON)
  - URL (automatically creates/updates TrackedPage)

#### 2. Brief-TrackedPage Relationship ✅
- **Automatic Management**:
  - Creating a Brief with URL automatically creates a TrackedPage
  - Updating Brief's URL updates or creates associated TrackedPage
  - Brief URL field always reflects the associated TrackedPage's URL
  - One-to-one relationship maintained automatically
  - No manual TrackedPage management needed
  - Inherits language and tenant context from Brief
  - Default status set to ACTIVE
  - Default page type set to LANDING

#### 3. Brief Sections ✅
- **Overview Section**
  - Title and description
  - Status and priority
  - Focus keyword
  - Country and language
  - URL and metadata

- **Performance Section**
  - Rank tracking
  - Visibility metrics
  - Traffic analysis
  - Historical data

- **Keyword Analysis Section**
  - Focus keyword analysis
  - Search volume
  - Keyword difficulty
  - Related keywords

- **Competitor Analysis Section**
  - Competitor list
  - Average word count
  - Common topics
  - Content gaps

- **SEO Structure Section**
  - Title tag suggestions
  - Meta description
  - Heading structure
  - Internal linking

- **Content Analysis Section**
  - Readability score
  - Content gaps
  - Improvement suggestions
  - Word count analysis

#### 4. Keyword Placement System ✅
- **Features**
  - Manual keyword placement
  - AI-suggested placements
  - Heading-level targeting
  - Position tracking
  - Historical placement data

- **Placement Management**
  - Create/delete placements
  - Track manual vs. AI suggestions
  - Position optimization
  - Keyword density analysis

#### 5. SERP Analysis ✅
- Fetches top 5 competitors for the focus keyword
- Stores competitor URLs and metadata
- **Error Handling**:
  - Empty keyword validation
  - SERPAPI error tracking
  - Updates brief status and metadata with error details
  - Maintains error history in brief_metadata

### Error Handling & Validation

#### 1. Input Validation
- Schema-level validation for all inputs
- Empty keyword prevention
- Priority range checking (1-5)
- Required field enforcement

#### 2. Processing Errors
- **SERP Errors**:
  - Invalid keyword handling
  - API failures
  - Empty results

- **Scraping Errors**:
  - Connection failures
  - Invalid content
  - Timeout handling

#### 3. Error Reporting
- Structured error metadata
- Error type classification
- Timestamp tracking
- Full error messages preserved

### Data Retention
- Competitor snapshots kept for minimum 3 months
- Brief processing history maintained indefinitely
- Error logs retained for debugging

### Testing & Quality
- End-to-end test coverage
- Mock API support
- Error scenario testing
- Performance monitoring

### Monitoring & Metrics
- Processing success rates
- Error frequency by type
- Snapshot freshness
- Processing duration

### Future Enhancements
1. Configurable snapshot retention
2. Advanced error recovery
3. Parallel processing optimization
4. Content change detection
5. Historical trend analysis

## 8. Background Tasks (ARQ)
- name: "Async Tasks with ARQ"
    description: >
      - Keep long-running, resource-intensive tasks off the request/response cycle. 
      - Define tasks in `core/worker/functions.py` and list them in `core/worker/settings.py`.
      - Spin up an ARQ worker as a separate service or container to process the tasks.

### ARQ Implementation Details

#### 1. Task Processing Architecture
- **Non-blocking Execution**: Using ARQ v0.26.1 with Redis for high-performance job queues
- **Parallel Processing**: Multiple jobs run simultaneously using asyncio Task pools
- **Task Isolation**: Each task runs in its own context to prevent memory leaks
- **Resource Management**: Connection pools for HTTP and database connections

#### 2. Core Tasks
- **SERP Analysis**:
  - Asynchronous SERP API calls
  - Parallel processing of search results
  - Automatic retry on API failures
  
- **Content Scraping**:
  - Parallel scraping of competitor pages
  - Concurrent snapshot creation
  - Automatic rate limiting and retry logic

#### 3. Performance Characteristics
- **Concurrency**: Up to hundreds of simultaneous tasks
- **Processing Speed**: ~5-10 seconds per competitor page
- **Resource Usage**: 
  - Optimized memory usage through connection pooling
  - Redis-based job queue for persistence
  - Automatic cleanup of completed jobs

#### 4. Error Handling & Resilience
- **Automatic Retries**: Failed tasks retry with exponential backoff
- **Error Tracking**: Detailed error logging in task metadata
- **Transaction Safety**: Database operations wrapped in transactions
- **State Recovery**: Automatic recovery of interrupted tasks

#### 5. Monitoring & Observability
- **Task Status**: Real-time status tracking via Redis
- **Performance Metrics**: 
  - Processing time per task
  - Queue length monitoring
  - Error rate tracking
- **Health Checks**: Automatic worker health monitoring

#### 6. Configuration
```python
# Worker Settings
REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    database=settings.REDIS_DB
)

WORKER_SETTINGS = {
    'redis_settings': REDIS_SETTINGS,
    'max_jobs': 100,  # Maximum concurrent jobs
    'job_timeout': 300,  # 5 minutes
    'keep_result': 24 * 60 * 60,  # 24 hours
    'health_check_interval': 30,  # 30 seconds
}
```

## Tracked Page Analysis System

### Overview
The Tracked Page Analysis System provides comprehensive content analysis for tracked pages associated with briefs, enabling direct comparison with competitor pages while maintaining separate models for flexibility.

### Core Features

#### 1. PageSnapshot Enhancement ✅
- **Existing Fields**
  - URL and title
  - Content and raw HTML
  - Content hash for change detection
  - Page metadata
  - Scraped timestamp
  - Heading structure

- **Analysis Fields**
  ```json
  {
    "version": "1.0",
    "analyzed_at": null,
    "structured_data": {
      "schemas_found": [],
      "by_type": {},
      "counts": {
        "json_ld": 0,
        "microdata": 0,
        "rdfa": 0,
        "opengraph": 0
      }
    },
    "content_elements": {
      "faqs": {
        "count": 0,
        "items": [],
        "has_schema_markup": false
      },
      "images": {
        "count": 0,
        "with_alt": 0,
        "details": []
      },
      "tables": {
        "count": 0,
        "with_headers": 0,
        "details": []
      },
      "links": {
        "internal_count": 0,
        "external_count": 0,
        "internal_links": [],
        "external_links": []
      },
      "ctas": {
        "count": 0,
        "items": [],
        "by_section": {}
      }
    },
    "seo_metrics": {
      "text_html_ratio": null,
      "word_count": null,
      "heading_structure": {
        "h1_count": 0,
        "h2_count": 0,
        "h3_count": 0,
        "h4_count": 0,
        "h5_count": 0,
        "h6_count": 0
      },
      "keyword_density": {},
      "meta_tags": {
        "title": null,
        "description": null,
        "robots": null,
        "canonical": null
      }
    },
    "performance_metrics": {
      "load_time": null,
      "page_size": null,
      "resource_counts": {
        "scripts": 0,
        "stylesheets": 0,
        "images": 0,
        "fonts": 0
      }
    }
  }
  ```

### Brief Processing Workflow ✅

#### 1. Automatic Processing
- **Trigger Points**
  - Brief creation with URL
  - Brief URL update
  - Manual reprocessing

#### 2. Processing Steps
1. **Tracked Page Analysis**
   - Creates PageSnapshot
   - Queues heading extraction
   - Queues content analysis
   - Queues keyword extraction (source='tracked_page')

2. **SERP Analysis**
   - Performs SERP search
   - Identifies competitors
   - Creates competitor records

3. **Competitor Analysis**
   - Scrapes competitor pages
   - Creates CompetitorSnapshots
   - Extracts keywords (source='competitor')

#### 3. Data Storage
- **Snapshots**
  - `PageSnapshot` for tracked pages
  - `CompetitorSnapshot` for competitors
  - Matching analysis fields for comparison

- **Keywords**
  - Global `Keyword` table for all keywords
  - `BriefKeyword` for tracked page keywords (source='tracked_page')
  - `CompetitorSnapshotKeyword` for competitor keywords

### Analysis Components ✅

#### 1. Content Analysis
- **Structured Data**
  - Schema.org detection
  - OpenGraph parsing
  - Microdata extraction

- **Content Elements**
  - FAQ detection
  - Image analysis
  - Table structure
  - Link categorization
  - CTA identification

- **SEO Metrics**
  - Text/HTML ratio
  - Word count
  - Heading structure
  - Meta tag analysis

#### 2. Keyword Analysis
- **Extraction Sources**
  - Tracked page content
  - Competitor content
  - SERP results

- **Storage Strategy**
  - Global keyword library
  - Source-specific associations
  - Score tracking per source

#### 3. Performance Metrics
- **Resource Analysis**
  - Page size
  - Script count
  - Stylesheet count
  - Image count
  - Font usage

### Integration Points ✅

#### 1. Brief System
- Automatic trigger on brief creation/update
- Status tracking in brief metadata
- Error handling and reporting

#### 2. Competitor System
- Shared analysis structure
- Comparable metrics
- Source tracking

#### 3. Keyword System
- Unified keyword library
- Source-specific associations
- Score aggregation

### Error Handling ✅

#### 1. Scraping Errors
- Failed snapshot creation
- Error message storage
- Status tracking

#### 2. Analysis Errors
- Partial analysis storage
- Error categorization
- Recovery mechanisms

### Monitoring & Metrics ✅

#### 1. Processing Status
- Brief status tracking
- Task completion monitoring
- Error rate tracking

#### 2. Analysis Quality
- Content coverage metrics
- Keyword extraction success
- Analysis completeness

### Future Enhancements 🔄

#### 1. Analysis Improvements
- Real-time content monitoring
- Advanced change detection
- AI-powered content suggestions

#### 2. Integration Enhancements
- Real-time competitor tracking
- Advanced comparison features
- Trend analysis

#### 3. Performance Optimization
- Parallel processing
- Caching strategies
- Resource optimization

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## 8. Background Tasks (ARQ)
- name: "Async Tasks with ARQ"
    description: >
      - Keep long-running, resource-intensive tasks off the request/response cycle. 
      - Define tasks in `core/worker/functions.py` and list them in `core/worker/settings.py`.
      - Spin up an ARQ worker as a separate service or container to process the tasks.

### ARQ Implementation Details

#### 1. Task Processing Architecture
- **Non-blocking Execution**: Using ARQ v0.26.1 with Redis for high-performance job queues
- **Parallel Processing**: Multiple jobs run simultaneously using asyncio Task pools
- **Task Isolation**: Each task runs in its own context to prevent memory leaks
- **Resource Management**: Connection pools for HTTP and database connections

#### 2. Core Tasks
- **SERP Analysis**:
  - Asynchronous SERP API calls
  - Parallel processing of search results
  - Automatic retry on API failures
  
- **Content Scraping**:
  - Parallel scraping of competitor pages
  - Concurrent snapshot creation
  - Automatic rate limiting and retry logic

#### 3. Performance Characteristics
- **Concurrency**: Up to hundreds of simultaneous tasks
- **Processing Speed**: ~5-10 seconds per competitor page
- **Resource Usage**: 
  - Optimized memory usage through connection pooling
  - Redis-based job queue for persistence
  - Automatic cleanup of completed jobs

#### 4. Error Handling & Resilience
- **Automatic Retries**: Failed tasks retry with exponential backoff
- **Error Tracking**: Detailed error logging in task metadata
- **Transaction Safety**: Database operations wrapped in transactions
- **State Recovery**: Automatic recovery of interrupted tasks

#### 5. Monitoring & Observability
- **Task Status**: Real-time status tracking via Redis
- **Performance Metrics**: 
  - Processing time per task
  - Queue length monitoring
  - Error rate tracking
- **Health Checks**: Automatic worker health monitoring

#### 6. Configuration
```python
# Worker Settings
REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    database=settings.REDIS_DB
)

WORKER_SETTINGS = {
    'redis_settings': REDIS_SETTINGS,
    'max_jobs': 100,  # Maximum concurrent jobs
    'job_timeout': 300,  # 5 minutes
    'keep_result': 24 * 60 * 60,  # 24 hours
    'health_check_interval': 30,  # 30 seconds
}
```

## Tracked Page Analysis System

### Overview
The Tracked Page Analysis System provides comprehensive content analysis for tracked pages associated with briefs, enabling direct comparison with competitor pages while maintaining separate models for flexibility.

### Core Features

#### 1. PageSnapshot Enhancement ✅
- **Existing Fields**
  - URL and title
  - Content and raw HTML
  - Content hash for change detection
  - Page metadata
  - Scraped timestamp
  - Heading structure

- **Analysis Fields**
  ```json
  {
    "version": "1.0",
    "analyzed_at": null,
    "structured_data": {
      "schemas_found": [],
      "by_type": {},
      "counts": {
        "json_ld": 0,
        "microdata": 0,
        "rdfa": 0,
        "opengraph": 0
      }
    },
    "content_elements": {
      "faqs": {
        "count": 0,
        "items": [],
        "has_schema_markup": false
      },
      "images": {
        "count": 0,
        "with_alt": 0,
        "details": []
      },
      "tables": {
        "count": 0,
        "with_headers": 0,
        "details": []
      },
      "links": {
        "internal_count": 0,
        "external_count": 0,
        "internal_links": [],
        "external_links": []
      },
      "ctas": {
        "count": 0,
        "items": [],
        "by_section": {}
      }
    },
    "seo_metrics": {
      "text_html_ratio": null,
      "word_count": null,
      "heading_structure": {
        "h1_count": 0,
        "h2_count": 0,
        "h3_count": 0,
        "h4_count": 0,
        "h5_count": 0,
        "h6_count": 0
      },
      "keyword_density": {},
      "meta_tags": {
        "title": null,
        "description": null,
        "robots": null,
        "canonical": null
      }
    },
    "performance_metrics": {
      "load_time": null,
      "page_size": null,
      "resource_counts": {
        "scripts": 0,
        "stylesheets": 0,
        "images": 0,
        "fonts": 0
      }
    }
  }
  ```

### Brief Processing Workflow ✅

#### 1. Automatic Processing
- **Trigger Points**
  - Brief creation with URL
  - Brief URL update
  - Manual reprocessing

#### 2. Processing Steps
1. **Tracked Page Analysis**
   - Creates PageSnapshot
   - Queues heading extraction
   - Queues content analysis
   - Queues keyword extraction (source='tracked_page')

2. **SERP Analysis**
   - Performs SERP search
   - Identifies competitors
   - Creates competitor records

3. **Competitor Analysis**
   - Scrapes competitor pages
   - Creates CompetitorSnapshots
   - Extracts keywords (source='competitor')

#### 3. Data Storage
- **Snapshots**
  - `PageSnapshot` for tracked pages
  - `CompetitorSnapshot` for competitors
  - Matching analysis fields for comparison

- **Keywords**
  - Global `Keyword` table for all keywords
  - `BriefKeyword` for tracked page keywords (source='tracked_page')
  - `CompetitorSnapshotKeyword` for competitor keywords

### Analysis Components ✅

#### 1. Content Analysis
- **Structured Data**
  - Schema.org detection
  - OpenGraph parsing
  - Microdata extraction

- **Content Elements**
  - FAQ detection
  - Image analysis
  - Table structure
  - Link categorization
  - CTA identification

- **SEO Metrics**
  - Text/HTML ratio
  - Word count
  - Heading structure
  - Meta tag analysis

#### 2. Keyword Analysis
- **Extraction Sources**
  - Tracked page content
  - Competitor content
  - SERP results

- **Storage Strategy**
  - Global keyword library
  - Source-specific associations
  - Score tracking per source

#### 3. Performance Metrics
- **Resource Analysis**
  - Page size
  - Script count
  - Stylesheet count
  - Image count
  - Font usage

### Integration Points ✅

#### 1. Brief System
- Automatic trigger on brief creation/update
- Status tracking in brief metadata
- Error handling and reporting

#### 2. Competitor System
- Shared analysis structure
- Comparable metrics
- Source tracking

#### 3. Keyword System
- Unified keyword library
- Source-specific associations
- Score aggregation

### Error Handling ✅

#### 1. Scraping Errors
- Failed snapshot creation
- Error message storage
- Status tracking

#### 2. Analysis Errors
- Partial analysis storage
- Error categorization
- Recovery mechanisms

### Monitoring & Metrics ✅

#### 1. Processing Status
- Brief status tracking
- Task completion monitoring
- Error rate tracking

#### 2. Analysis Quality
- Content coverage metrics
- Keyword extraction success
- Analysis completeness

### Future Enhancements 🔄

#### 1. Analysis Improvements
- Real-time content monitoring
- Advanced change detection
- AI-powered content suggestions

#### 2. Integration Enhancements
- Real-time competitor tracking
- Advanced comparison features
- Trend analysis

#### 3. Performance Optimization
- Parallel processing
- Caching strategies
- Resource optimization

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## 8. Background Tasks (ARQ)
- name: "Async Tasks with ARQ"
    description: >
      - Keep long-running, resource-intensive tasks off the request/response cycle. 
      - Define tasks in `core/worker/functions.py` and list them in `core/worker/settings.py`.
      - Spin up an ARQ worker as a separate service or container to process the tasks.

### ARQ Implementation Details

#### 1. Task Processing Architecture
- **Non-blocking Execution**: Using ARQ v0.26.1 with Redis for high-performance job queues
- **Parallel Processing**: Multiple jobs run simultaneously using asyncio Task pools
- **Task Isolation**: Each task runs in its own context to prevent memory leaks
- **Resource Management**: Connection pools for HTTP and database connections

#### 2. Core Tasks
- **SERP Analysis**:
  - Asynchronous SERP API calls
  - Parallel processing of search results
  - Automatic retry on API failures
  
- **Content Scraping**:
  - Parallel scraping of competitor pages
  - Concurrent snapshot creation
  - Automatic rate limiting and retry logic

#### 3. Performance Characteristics
- **Concurrency**: Up to hundreds of simultaneous tasks
- **Processing Speed**: ~5-10 seconds per competitor page
- **Resource Usage**: 
  - Optimized memory usage through connection pooling
  - Redis-based job queue for persistence
  - Automatic cleanup of completed jobs

#### 4. Error Handling & Resilience
- **Automatic Retries**: Failed tasks retry with exponential backoff
- **Error Tracking**: Detailed error logging in task metadata
- **Transaction Safety**: Database operations wrapped in transactions
- **State Recovery**: Automatic recovery of interrupted tasks

#### 5. Monitoring & Observability
- **Task Status**: Real-time status tracking via Redis
- **Performance Metrics**: 
  - Processing time per task
  - Queue length monitoring
  - Error rate tracking
- **Health Checks**: Automatic worker health monitoring

#### 6. Configuration
```python
# Worker Settings
REDIS_SETTINGS = RedisSettings(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    database=settings.REDIS_DB
)

WORKER_SETTINGS = {
    'redis_settings': REDIS_SETTINGS,
    'max_jobs': 100,  # Maximum concurrent jobs
    'job_timeout': 300,  # 5 minutes
    'keep_result': 24 * 60 * 60,  # 24 hours
    'health_check_interval': 30,  # 30 seconds
}
``` 