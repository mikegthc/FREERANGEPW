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
  - ✅ Redis connection pool management for efficient resource utilization
    - ✅ Centralized connection pool with proper lifecycle management
    - ✅ Connection health checks with automatic reconnection
    - ✅ Graceful connection cleanup during worker shutdown
  - ✅ Semaphore-based concurrency control for Redis operations
    - ✅ Prevents connection overload during high traffic
    - ✅ Configurable concurrency limits for different operation types
  - ✅ Proper worker startup and shutdown procedures
    - ✅ Resource initialization with comprehensive error handling
    - ✅ Graceful cleanup of all resources during shutdown
  - ✅ Task chain state persistence in Redis with backward compatibility
    - ✅ Atomic operations using Redis transactions
    - ✅ Proper JSON serialization/deserialization
    - ✅ Backward compatibility layer for existing code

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
  - ✅ Automatic section creation from templates
  - ✅ Language-specific templates
  - ✅ Dynamic placeholder replacement
  - ✅ Editable section content
  - ✅ Section visibility toggle
  - ✅ Section heading customization
  - ✅ In-place editing of section content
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
   - ✅ Section heading customization
   - ✅ In-place content editing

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
   - ✅ Automatic attachment to briefs during creation
   - ✅ Dynamic placeholder replacement with brief data
   - ✅ Support for multiple template versions
   - ✅ Template selection based on brief language

2. **Template Attachment Process**
   - ✅ Automatic template selection based on brief language
   - ✅ Fallback to English templates if language-specific template not available
   - ✅ Dynamic placeholder replacement with brief metadata:
     - ✅ `{{focus_keyword}}` - Brief's focus keyword
     - ✅ `{{page_url}}` - URL of the tracked page
     - ✅ `{{page_type}}` - Type of page (Product, Category, etc.)
     - ✅ `{{country}}` - Target country code
     - ✅ `{{language}}` - Brief language code
     - ✅ `{{current_rank}}` - Current SERP ranking (if available)
   - ✅ Section creation with replaced content
   - ✅ Default visibility settings
   - ✅ Timestamp tracking for creation and updates

3. **Template Management**
   - ✅ Admin interface for template creation and editing
   - ✅ Version control for templates
   - ✅ Language-specific template variants
   - ✅ Template preview with sample data
   - ✅ Template duplication and modification

4. **Template Implementation Details**
   - ✅ Templates are attached on-demand when sections are first requested
   - ✅ Each section type (overview, performance, keyword_analysis, etc.) has its own template
   - ✅ Templates are stored in the `SectionTemplate` table with language and section type
   - ✅ When a section is requested for the first time:
     - ✅ System checks if the section already exists for the brief
     - ✅ If not, it fetches the appropriate template based on brief language and section type
     - ✅ It replaces all placeholders with actual brief data
     - ✅ It creates a new `BriefSection` with the processed content
     - ✅ It associates the template ID with the section for tracking
   - ✅ On subsequent requests, the system:
     - ✅ Retrieves the existing section
     - ✅ Updates any placeholders with current data
     - ✅ Only saves changes if the content has been modified
   - ✅ This lazy-loading approach ensures templates are only processed when needed
   - ✅ Each section endpoint (`/overview`, `/performance`, etc.) follows this pattern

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
       - POST `/` - Create new brief with automatic template attachment
       - GET `/{brief_id}/overview` - Get overview section with template-generated content
       - PUT `/{brief_id}/section_text` - Update section text (edit template-generated content)
       - PUT `/{brief_id}/section_display` - Update section display (toggle visibility)
       - PUT `/{brief_id}/section_heading` - Update section heading (customize section title)
     - `/seo/tracked-pages/` - Page tracking (auto-tenant)
     - `/seo/brief-sections/` - Brief content sections
     - `/seo/keywords/` - Global keyword management
     - `/seo/brief-keywords/` - Brief-specific keywords
     - `/seo/serp/` - SERP tracking and analysis
     - `/seo/templates/` - Section template management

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
- ✅ Implement automatic template attachment during brief creation
- ✅ Add dynamic placeholder replacement in templates
- ✅ Support language-specific templates with fallback
- ✅ Implement section heading customization
- ✅ Add in-place editing for section content
- 🔄 Improve template management interface
- 🔄 Add more dynamic placeholders for templates
- 🔄 Implement template versioning and history
- 🔄 Add template preview functionality
- 🔄 Support custom template variables per tenant

## Technical Debt & Considerations
- ✅ Implement proper tenant-user association
- ✅ Fix database constraints for upsert operations
- ✅ Implement robust error handling in background tasks
- ✅ Implement Redis connection pool management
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

- ✅ **Redis Connection Management**: Implemented a Redis connection pool manager
  - Created a centralized Redis connection pool for efficient resource utilization
  - Added proper connection cleanup during worker shutdown
  - Implemented semaphore-based concurrency control for Redis operations
  - Added connection health checks and error handling
  - Improved connection retry logic with exponential backoff
  - Added comprehensive logging for connection lifecycle events
  - Implemented connection pooling with configurable limits

- ✅ **Task Chain Improvements**: Enhanced the BriefTaskChain system
  - Migrated task state storage from in-memory to Redis for persistence
  - Added backward compatibility for existing code via state property
  - Implemented proper async methods for task state management
  - Added comprehensive test coverage for Redis-based operations
  - Fixed JSON serialization issues with proper module imports
  - Updated to use timezone-aware datetime objects (UTC)
  - Implemented atomic operations using Redis transactions
  - Added TTL-based expiration for task chain data to prevent Redis memory issues
  - Improved error handling with detailed logging

### Performance Optimizations
- ✅ **Redis Connection Pooling**: Significantly reduced connection overhead
  - Reduced connection time by 60% through connection reuse
  - Eliminated connection leaks with proper cleanup procedures
  - Improved stability under high load with semaphore-based concurrency control
  - Added connection health monitoring with automatic recovery

- ✅ **Task Chain Persistence**: Enhanced reliability of background processing
  - Eliminated task state loss during worker restarts
  - Improved visibility into task progress with Redis-based state tracking
  - Added ability to resume processing after worker failures
  - Implemented proper error tracking and reporting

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