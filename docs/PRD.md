# AI Marketing Suite - Product Requirements Document (PRD)

## Project Overview
The AI Marketing Suite is a comprehensive platform designed to help manage and optimize SEO content across multiple tenants. The system follows a hierarchical structure: Tenants → Projects → Tracked Pages → Briefs, allowing for organized content management and SEO optimization.

## Technical Stack

### Backend
- **Framework**: FastAPI
  - Chosen for its high performance, async support, and automatic OpenAPI documentation
  - Built-in dependency injection and validation via Pydantic
- **Database**: PostgreSQL with SQLAlchemy
  - Async support via SQLAlchemy 2.0
  - FastCRUD for standardized CRUD operations
  - JSONB for flexible data storage
- **Authentication**: JWT
  - Access and refresh token mechanism
  - Token blacklisting for secure logout
- **Background Tasks**: ARQ with Redis
  - Async task queue for handling long-running operations
- **Code Quality**:
  - Ruff & Flake8 for linting
  - Black for code formatting
  - Pre-commit hooks for automated checks
  - Pytest for testing

### Frontend
- **Framework**: Nuxt.js
  - Vue.js-based framework with SSR capabilities
- **UI**: 
  - TailwindCSS for utility-first styling
  - Shadcn/UI for beautiful, accessible components

## Core Features Implemented

### Multi-tenancy
- ✅ Hierarchical data model:
  - ✅ Tenants (Organizations)
  - ✅ Projects (Groups of related pages)
  - ✅ Tracked Pages (Individual URLs)
  - ✅ Briefs (SEO recommendations)
- 🔄 Role-based access control within tenants:
  - ✅ Admin: Full tenant management
  - 🔄 SEO Manager: Project and page management
  - 🔄 Content Editor: Brief creation and editing
  - ✅ Viewer: Read-only access

### Authentication & Authorization
- ✅ JWT-based authentication
- ✅ Token refresh mechanism
- ✅ Token blacklisting for logout
- ✅ Role-based access control
- 🔄 Rate limiting per user/tier

### SEO Management
- ✅ Page tracking with metadata
- ✅ Multiple language support (EN, DE, FR, IT, ES)
- ✅ Page types (Product, Category, Blog, Landing)
- ✅ Page statuses (Active, Archived, Draft)
- ✅ SEO brief creation and management
- ✅ Structured brief sections
- ✅ Keyword management and tracking
- 🔄 SERP tracking and analysis
- ✅ Page snapshots and content tracking
- 🔄 Performance metrics tracking

## Database Schema

### Core Entities
1. **Tenant**
   - Basic info (name, description)
   - User associations with roles
   - Full audit trail

2. **User**
   - Authentication details
   - Role-based permissions
   - Tenant associations

3. **Project**
   - Tenant-specific grouping
   - Page organization
   - Full audit trail

4. **TrackedPage**
   - URL and metadata
   - Language and status tracking
   - Type classification
   - Performance metrics

### SEO-Specific Entities
1. **Brief**
   - Structured sections
   - Keyword associations
   - Full audit trail
   - User tracking for document ownership
   - Main document that requires full tracking

2. **BriefSection**
   - Modular content organization
   - Display controls
   - Section-level comments
   - No user tracking needed (associated with Brief)

3. **Keyword**
   - Global keyword library
   - Tenant-specific collections
   - Usage tracking
   - No user tracking needed (global resource)

4. **BriefKeyword**
   - Association between Brief and Keyword
   - Keyword metrics (volume, difficulty)
   - AI suggestions
   - Competitor analysis
   - No user tracking needed (inherits context from Brief)

5. **SerpQuery & SerpEntry**
   - Search result tracking
   - Competitor monitoring
   - Historical data
   - No user tracking needed (system-generated data)

6. **PageSnapshot**
   - Content versioning
   - Heading structure
   - Metadata tracking
   - No user tracking needed (system-generated data)

7. **PerformanceMetrics**
   - Time-series data
   - KPI tracking
   - Insights storage
   - No user tracking needed (system-generated data)

### Collaboration Features
1. **Comment System**
   - Polymorphic comments
   - Multi-level discussions
   - User attribution

2. **Audit Trail**
   - Creation and modification tracking
   - User attribution
   - Soft deletion support

## Implementation Plan

### Phase 1: Core SEO Features ✅
1. **Pydantic Schemas**
   - [✅] Brief and BriefSection schemas
   - [✅] Comment schemas with polymorphic support
   - [✅] Keyword and BriefKeyword schemas
   - [✅] PageSnapshot and SnapshotHeading schemas
   - [✅] SerpQuery and SerpEntry schemas
   - [✅] PerformanceMetrics schemas

2. **FastCRUD Operations**
   - [✅] Brief and BriefSection CRUD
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
   - [🔄] Brief workflow validation
     - 🔄 Section ordering and visibility
     - 🔄 Keyword suggestion rules
   - [✅] Comment permissions
     - ✅ Target-specific access control
     - ✅ Edit/delete policies
   - [✅] Keyword management rules
     - ✅ Duplicate detection
     - ✅ Metric validation
     - 🔄 AI suggestion handling

### Phase 2: SERP & Performance Tracking 📝
1. **Pydantic Schemas**
   - [ ] SERP tracking request/response schemas
   - [ ] Performance metrics aggregation schemas
   - [ ] Historical data schemas

2. **FastCRUD Operations**
   - [ ] SERP data CRUD with caching
   - [ ] Performance metrics CRUD with aggregation
   - [ ] Historical data management

3. **API Endpoints**
   - [✓] SERP tracking endpoints
     - Query scheduling
     - Result retrieval
     - Competitor tracking
   - [✓] Performance metrics endpoints
     - Data collection
     - Aggregation
     - Reporting

4. **Business Logic & Validation**
   - [ ] SERP tracking rules
     - Rate limiting
     - Data freshness
   - [ ] Performance metrics validation
     - Data integrity
     - Aggregation rules

### Phase 3: Page Snapshots & Content Analysis 📝
1. **Pydantic Schemas**
   - [ ] Snapshot request/response schemas
   - [ ] Content analysis schemas
   - [ ] Heading structure schemas

2. **FastCRUD Operations**
   - [✓] Snapshot CRUD with versioning
   - [✓] Content analysis CRUD
   - [✓] Heading management CRUD

3. **API Endpoints**
   - [✓] Snapshot management endpoints
     - Capture scheduling
     - Version management
     - Content comparison
   - [✓] Content analysis endpoints
     - Analysis triggers
     - Result retrieval

4. **Business Logic & Validation**
   - [✓] Snapshot rules
     - Storage optimization
     - Version retention
   - [✓] Content analysis validation
     - Analysis parameters
     - Result validation

### Phase 4: Integration & Advanced Features 📝
1. **Pydantic Schemas**
   - [ ] Integration schemas
   - [ ] Batch operation schemas
   - [ ] Export/import schemas

2. **FastCRUD Operations**
   - [✓] Integration CRUD
   - [✓] Batch operation handlers
   - [✓] Export/import handlers

3. **API Endpoints**
   - [✓] Integration endpoints
     - Third-party connections
     - Data synchronization
   - [✓] Batch operation endpoints
     - Bulk updates
     - Mass actions

4. **Business Logic & Validation**
   - [✓] Integration rules
     - API key management
     - Rate limiting
   - [✓] Batch operation validation
     - Size limits
     - Validation rules

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## Next Steps

### High Priority
1. **API Implementation**
   - ✅ Core CRUD operations
   - ✅ Authentication endpoints
   - ✅ Basic SEO management
   - 🔄 SERP tracking endpoints
   - 🔄 Performance metrics API

2. **Background Tasks**
   - Set up ARQ worker
   - Implement SERP tracking jobs
   - Add snapshot collection
   - Schedule performance updates

3. **Frontend Development**
   - Basic layout and navigation
   - Authentication flows
   - SEO management interface
   - Brief editor

### Medium Priority
1. **Advanced Features**
   - AI-powered suggestions
   - Competitor analysis
   - Content optimization
   - Performance reporting

2. **Testing & Documentation**
   - ✅ Happy path testing
   - Integration tests
   - API documentation
   - User guides

3. **Monitoring & Logging**
   - Error tracking
   - Performance monitoring
   - User activity logging
   - System health checks

### Low Priority
1. **Analytics & Reporting**
   - Custom dashboards
   - Export functionality
   - Data visualization
   - Trend analysis

2. **Integration**
   - Third-party SEO tools
   - Analytics platforms
   - Content management systems
   - Team collaboration tools

3. **Optimization**
   - Query optimization
   - Caching strategy
   - Background job tuning
   - Resource usage

## Technical Debt & Considerations
- ✅ Implement proper tenant-user association
- ✅ Add comprehensive error handling
- ✅ Implement proper logging system
- ✅ Add database migrations
- 🔄 Set up proper development/staging/production environments
- 🔄 Implement proper backup and restore procedures

## API Endpoints

### Implemented ✅
- `/api/v1/login/access-token`
- `/api/v1/logout`
- `/api/v1/seo/tenants/`
- `/api/v1/seo/projects/`
- `/api/v1/seo/tracked-pages/`
- `/api/v1/seo/briefs/`
- `/api/v1/seo/brief-sections/`
- `/api/v1/seo/comments/`
- `/api/v1/seo/keywords/`
- `/api/v1/seo/brief-keywords/`
- `/api/v1/seo/keywords/{keyword_id}/metrics`
- `/api/v1/audit`

### In Progress 🔄
- SERP tracking endpoints
- Performance metrics endpoints
- Snapshot management
- Analytics endpoints

### To Be Implemented 📝
- Batch operations
- Export/import functionality
- Webhook support
- Integration endpoints

## Performance Considerations
- ✅ Database schema optimization
- ✅ Proper indexing
- 🔄 Caching strategy
- 🔄 Connection pooling
- ✅ Pagination support
- 🔄 Request/response compression

## Security Checklist
- ✅ JWT implementation
- ✅ Password hashing
- ✅ Role-based access control
- 🔄 Rate limiting implementation
- 🔄 API key management
- 🔄 Security headers
- ✅ Input validation
- ✅ Output encoding
- 🔄 CSRF protection
- 🔄 Security scanning

Legend:
- ✅ Completed
- 🔄 In Progress
- 📝 Planned

## Implementation Status

### Schemas
- [✅] Comment schemas with polymorphic support
- [✅] Keyword and BriefKeyword schemas
- [✅] PageSnapshot and SnapshotHeading schemas
- [✅] SerpQuery and SerpEntry schemas
- [✅] PerformanceMetrics schemas

### CRUD Operations
- [✅] Comment CRUD with polymorphic support
- [✅] Keyword and BriefKeyword CRUD operations
- [✅] PageSnapshot and SnapshotHeading CRUD operations
- [✅] SerpQuery and SerpEntry CRUD operations
- [✅] PerformanceMetrics CRUD operations

### API Endpoints
- [✅] Comment management endpoints
- [✅] Keyword management endpoints
- [✅] PageSnapshot management endpoints
- [🔄] SERP tracking endpoints
- [🔄] Performance metrics endpoints

### Frontend Components
- [ ] Comment interface with polymorphic support
- [ ] Keyword management interface
- [ ] Brief-keyword association UI
- [ ] PageSnapshot viewer and comparison tool
- [ ] SERP tracking dashboard
- [ ] Performance metrics visualization

### Additional Features
- [🔄] Redis caching implementation
- [🔄] Rate limiting configuration
- [🔄] Background tasks setup
- [ ] Email notifications
- [ ] Export functionality
- [ ] Batch operations
- [ ] Advanced search and filtering
- [ ] Custom reporting 