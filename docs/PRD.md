# AI Marketing Suite - Product Requirements Document (PRD)

## Project Overview
The AI Marketing Suite is a comprehensive platform designed to help manage and optimize SEO content across multiple tenants built for Allianz SE and their Operational entities in various countries. The system follows a hierarchical structure: Tenants → Briefs, allowing for organized content management and SEO optimization. The main persona is the SEO Manager who creates and manages SEO briefs for their respective tenants' content manager to implement the SEO recommendations. Each tenant is a separate organization with their own content and SEO requirements, and tracked pages. 

## Technical Stack

### Backend ✅
- **Framework**: FastAPI
  - ✅ High performance, async support, and automatic OpenAPI documentation
  - ✅ Built-in dependency injection and validation via Pydantic
- **Database**: PostgreSQL with SQLAlchemy
  - ✅ Async support via SQLAlchemy 2.0
  - ✅ SQLAdmin interface for database management
  - ✅ Timezone-aware datetime handling
  - ✅ Proper unique constraints for upsert operations
- **Authentication**: JWT
  - ✅ Access and refresh token mechanism with HTTP-only cookies
  - ✅ Token blacklisting for secure logout
  - ✅ Superuser authentication verified
  - ✅ Automatic admin user creation
- **Background Tasks**: ARQ with Redis
  - ✅ Async task queue for handling long-running operations
  - ✅ Task status tracking and error handling
  - ✅ Automatic retries with exponential backoff
  - ✅ Robust error handling for failed job queuing
  - ✅ Defensive programming for None job objects
  - ✅ Proper queue naming and configuration
  - ✅ Connection retry logic with timeout handling
  - ✅ Diagnostic tools for troubleshooting
  - ✅ Job status tracking and monitoring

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

## Database Schema

#### 1. Core Entities ✅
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
   - ✅ Focus keyword and language settings
   - ✅ SERP tracking integration
   - ✅ Competitor analysis
   - ✅ Performance metrics

#### 2. SEO-Specific Entities ✅
1. **BriefSection**
   - ✅ Modular content organization
   - ✅ Display controls
   - ✅ Section-level comments
   - ✅ No user tracking needed (associated with Brief)
   - ✅ Section visibility toggle
   - ✅ Section text updates
   - ✅ Template support
   - ✅ Multi-language support

2. **Keyword**
   - ✅ Global keyword library
   - ✅ Tenant-specific collections
   - ✅ Usage tracking
   - ✅ No user tracking needed (global resource)
   - ✅ Language-specific keywords
   - ✅ Keyword metrics (volume, difficulty, score)
   - ✅ Competitor usage tracking
   - ✅ AI suggestion support

3. **BriefKeyword**
   - ✅ Association between Brief and Keyword
   - ✅ Keyword metrics (volume, difficulty)
   - ✅ AI suggestions
   - ✅ Competitor analysis
   - ✅ No user tracking needed (inherits context from Brief)
   - ✅ Primary keyword flag
   - ✅ Importance ranking
   - ✅ Eager loading of keyword relationship
   - ✅ Proper unique constraints for upsert operations

4. **Placement**
   - ✅ Keyword placement tracking
   - ✅ Heading association
   - ✅ Position tracking
   - ✅ Manual vs. AI suggestion flag
   - ✅ Timezone-aware timestamps
   - ✅ Tracked page association
   - ✅ No user tracking needed

#### 3. SERP & Competitor Analysis ✅
1. **SerpQuery**
   - ✅ Query tracking
   - ✅ Location and language context
   - ✅ Device targeting
   - ✅ Brief association
   - ✅ Cascade deletion of entries

2. **SerpEntry**
   - ✅ Rank tracking
   - ✅ URL and domain info
   - ✅ Snippet storage
   - ✅ Competitor page association

3. **CompetitorPage**
   - ✅ URL and domain tracking
   - ✅ Active status
   - ✅ Metadata storage
   - ✅ Snapshot history
   - ✅ Brief associations

4. **BriefCompetitor**
   - ✅ Primary/secondary competitor flag
   - ✅ Source tracking (SERP, manual, suggested)
   - ✅ First/last seen timestamps
   - ✅ Rank history
   - ✅ Metadata storage

5. **CompetitorSnapshot**
   - ✅ Content versioning
   - ✅ Raw HTML storage
   - ✅ Markdown conversion
   - ✅ Content analysis
   - ✅ Structured data extraction
   - ✅ Performance metrics
   - ✅ Heading structure
   - ✅ Keyword coverage

6. **CompetitorSnapshotKeyword**
   - ✅ Keyword coverage tracking
   - ✅ Relevance scoring
   - ✅ Proper unique constraints for upsert operations

#### 4. Content Analysis ✅
1. **PageSnapshot**
   - ✅ Content versioning
   - ✅ Change detection
   - ✅ Metadata tracking
   - ✅ Content analysis
   - ✅ Structured data
   - ✅ Content elements
   - ✅ SEO metrics
   - ✅ Performance metrics

2. **SnapshotHeading**
   - ✅ Heading hierarchy
   - ✅ Position tracking
   - ✅ Keyword placement association
   - ✅ Text content

3. **CompetitorHeading**
   - ✅ Heading hierarchy
   - ✅ Position tracking
   - ✅ Text content
   - ✅ Snapshot association

4. **PerformanceMetrics**
   - ✅ Traffic metrics
   - ✅ Click-through rates
   - ✅ Position tracking
   - ✅ Analytics integration
   - ✅ Insights storage

#### 5. Template System ✅
1. **SectionTemplate**
   - ✅ Language-specific templates
   - ✅ Section types
   - ✅ Default content
   - ✅ Version tracking
   - ✅ Soft deletion support

### Content Analysis System

#### 1. Analysis Components ✅
- **Structured Data**
  - Schema.org detection
  - OpenGraph parsing
  - Microdata extraction
  - Implementation counts

- **Content Elements**
  - FAQ detection and markup
  - Image analysis with alt text
  - Table structure analysis
  - Link categorization
  - CTA identification

- **SEO Metrics**
  - Text/HTML ratio
  - Word count
  - Heading structure
  - Keyword density
  - Meta tag analysis

- **Performance Metrics**
  - Load time tracking
  - Resource counting
  - Asset analysis
  - Size optimization

#### 2. Competitor Analysis ✅
- **Content Comparison**
  - Heading structure
  - Keyword usage
  - Content elements
  - Performance metrics

- **SERP Tracking**
  - Rank history
  - Snippet analysis
  - Domain patterns
  - Position changes

#### 3. Keyword Analysis ✅
- **Coverage Tracking**
  - Placement suggestions
  - Density analysis
  - Heading distribution
  - Competitor usage

- **Performance Metrics**
  - Volume tracking
  - Difficulty scoring
  - Usage patterns
  - Ranking correlation

### System Integration

#### 1. Analysis Pipeline ✅
- **Content Processing**
  - HTML parsing
  - Content extraction
  - Structure analysis
  - Metric calculation

- **Competitor Analysis**
  - SERP monitoring
  - Content scraping
  - Change detection
  - Pattern analysis

#### 2. Data Storage ✅
- **Versioning**
  - Content snapshots
  - Change tracking
  - History retention
  - Audit logging

- **Performance**
  - Efficient storage
  - Quick retrieval
  - Relationship optimization
  - Cascade handling

#### 3. API Integration ✅
- **External Services**
  - SERP API
  - Analytics platforms
  - Content analysis
  - Performance monitoring

- **Internal Systems**
  - Background tasks
  - Event handling
  - Cache management
  - Error tracking

### Future Enhancements 🔄

#### 1. Analysis Improvements
- Real-time content monitoring
- Advanced change detection
- AI-powered content suggestions
- Pattern recognition

#### 2. Integration Enhancements
- Real-time competitor tracking
- Advanced comparison features
- Trend analysis
- Predictive analytics

#### 3. Performance Optimization
- Parallel processing
- Caching strategies
- Resource optimization
- Query optimization

## Implementation Plan

### Phase 1: Core Functionality
- ✅ Implement basic tenant and user management
- ✅ Add brief creation and management
- ✅ Implement SERP tracking and competitor analysis
- ✅ Add content analysis and snapshot functionality
- ✅ Create template system for brief sections
- ✅ Implement background tasks for SERP analysis and competitor scraping
- ✅ Implement background tasks for competitor page scraping
- ✅ Implement background tasks for keyword analysis
- ✅ Implement background tasks for content analysis
 
### Phase 2: todo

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


## Next Steps
- 

## Technical Debt & Considerations
- ✅ Implement proper tenant-user association
- ✅ Fix database constraints for upsert operations
- ✅ Implement robust error handling in background tasks
- 🔄 Set up proper development/staging/production environments
- 🔄 Implement proper backup and restore procedures
- 🔄 Add frontend authentication integration

### Recent Improvements
- ✅ **Database Constraints**: Added proper unique constraints to tables that use upsert operations (ON CONFLICT)
  - Fixed CompetitorSnapshotKeyword constraint for keyword extraction
  - Ensured BriefKeyword has proper constraints for upsert operations
  - Updated SQLAlchemy code to reference constraints by name instead of columns

- ✅ **Background Task Robustness**: Improved error handling in ARQ job processing
  - Added defensive filtering of None job objects before processing results
  - Implemented proper error handling for failed job queuing
  - Added appropriate logging for edge cases
  - Fixed job ID consistency across nested task chains

## ARQ Background Tasks System

### Overview
The AI Marketing Suite uses ARQ with Redis for background task processing. This system handles resource-intensive operations like SERP searches, competitor scraping, content analysis, and keyword extraction.

> **Note**: We're using ARQ v0.26.3, which follows the v0.16+ approach of enqueueing jobs by name rather than directly calling functions. This provides better code separation between the frontend (API) and worker code.

### Key Components
- **Redis**: Message broker for job queuing
- **ARQ**: Async task queue library for Python
- **Worker**: Process that executes background tasks
- **Job**: Unit of work to be processed

### Configuration
- ✅ **Redis Connection Settings**: Properly configured with retry logic and error handling
  - Connection timeout: 5 seconds
  - Connection retries: 10 attempts
  - Retry delay: 1 second
  - Max connections: 10
  - Retry on timeout: Enabled

- ✅ **Worker Settings**: Optimized for performance and reliability
  - Queue name: 'arq:queue'
  - Max jobs: 10 concurrent jobs
  - Job timeout: 600 seconds (10 minutes)
  - Poll delay: 0.5 seconds
  - Max tries: 3 attempts per job
  - Health check interval: 30 seconds

### Troubleshooting Commands

#### Starting the Worker
```bash
# Start the worker in normal mode
poetry run arq src.app.core.worker.settings.WorkerSettings

# Start the worker with file watching (auto-reload on code changes)
poetry run arq src.app.core.worker.settings.WorkerSettings --watch src

# Start the worker in burst mode (process all jobs and exit)
poetry run arq src.app.core.worker.settings.WorkerSettings --burst

# Check if the worker is healthy
poetry run arq src.app.core.worker.settings.WorkerSettings --check
```

#### Diagnostic Scripts
```bash
# Test Redis connection
poetry run python src/scripts/test_redis_connection.py

# Enqueue a test job
poetry run python src/scripts/enqueue_test_job.py

# Check job status
poetry run python src/scripts/check_job_status.py <job_id>

# List queued jobs
poetry run python src/scripts/list_queued_jobs.py
```

### Common Issues and Solutions

#### "Received None from Redis" Errors
This error occurs when Redis fails to enqueue a job. Possible causes:
- **Queue Name Mismatch**: Ensure the queue name in WorkerSettings matches the actual queue name in Redis
- **Redis Connection Issues**: Check Redis host, port, and password settings
- **Function Registration**: Ensure all functions called in `enqueue_job` are properly registered with the ARQ worker

#### Job Not Being Processed
If jobs are enqueued but not processed:
- **Worker Not Running**: Ensure the ARQ worker is running
- **Queue Name Mismatch**: Verify the worker is listening on the correct queue
- **Job Expiration**: Check if jobs are expiring before being processed

#### Redis Connection Issues
If Redis connection is failing:
- **Redis Server**: Ensure Redis is running and accessible
- **Connection Settings**: Verify host, port, and password settings
- **Network Issues**: Check for firewall rules or network configuration problems

### Best Practices

#### Job Enqueuing
- Always check if the returned job object is None, which indicates enqueuing failed
- Use unique job IDs for idempotent operations
- Set appropriate timeouts for long-running jobs

#### Error Handling
- Implement proper error handling in job functions
- Use try/except blocks to catch and log errors
- Add appropriate retry logic for transient failures

#### Monitoring
- Regularly check worker health using the `--check` option
- Monitor Redis memory usage and connection count
- Log job completion status and execution time

#### Deployment
- Run multiple worker instances for high availability
- Use supervisor or systemd to manage worker processes
- Implement proper logging for troubleshooting

### Job Progress Tracking

The system implements a robust job progress tracking mechanism that allows frontend components to display real-time progress updates to users:

#### Progress Storage
- Progress information is stored in Redis using keys with pattern `job:progress:{job_id}`
- Each progress record contains:
  - Current step name
  - Status (in_progress, completed, failed)
  - Progress percentage (0-100)
  - Error messages (if any)
  - Detailed metadata

#### Progress Updates
- The `JobProgress` class in `core/worker/progress.py` handles progress updates
- Each major step in the `process_brief` function updates progress
- Progress is updated at the beginning and end of each step
- Error handling ensures progress is updated even when jobs fail

#### Frontend Integration
- The API provides an endpoint to fetch job progress: `/api/documents/{id}/processing-status`
- The frontend polls this endpoint to display real-time progress
- The `ProcessManager` component manages the UI for displaying progress
- The `ProcessingOverlay` component shows a visual representation of progress

#### Error Handling
- Failed steps are properly recorded with error messages
- The UI displays appropriate error messages to users
- Users can retry failed jobs directly from the UI
- Progress tracking continues even when some steps fail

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

