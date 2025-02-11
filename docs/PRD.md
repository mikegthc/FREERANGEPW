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
- Hierarchical data model:
  - Tenants (Organizations)
  - Projects (Groups of related pages)
  - Tracked Pages (Individual URLs)
  - Briefs (SEO recommendations)
- Role-based access control within tenants:
  - Admin: Full tenant management
  - Manager: Project and page management
  - Member: Brief creation
  - Viewer: Read-only access

### Authentication & Authorization
- JWT-based authentication
- Token refresh mechanism
- Token blacklisting for logout
- Role-based access control
- Rate limiting per user/tier

### SEO Management
- Page tracking with metadata
- Multiple language support
- KPI tracking
- SEO brief creation and management

## Key Implementation Details

### Database Models
- Proper audit fields (created_at, updated_at, deleted_at)
- Soft deletion support
- Foreign key constraints and indexes
- Many-to-many relationships (e.g., users-tenants)

### API Design
- RESTful endpoints following best practices
- Consistent error handling
- Input validation via Pydantic
- Proper status codes and responses
- Pagination support

### Security
- Password hashing with bcrypt
- HTTP-only cookies for refresh tokens
- Rate limiting
- CORS configuration
- Environment-based configuration

## Next Steps

### High Priority
1. **Tenant-User Association**
   - Implement tenant-user relationship checks in routes
   - Add tenant role validation
   - Update permission checks beyond just superuser

2. **Rate Limiting**
   - Implement tier-based rate limiting
   - Add rate limit headers
   - Configure Redis for rate limit storage

3. **Background Tasks**
   - Set up ARQ worker
   - Implement async SEO analysis tasks
   - Add task status tracking

### Medium Priority
1. **Caching**
   - Implement Redis caching for frequently accessed data
   - Add cache headers for client-side caching
   - Set up cache invalidation patterns

2. **Testing**
   - Add comprehensive test suite
   - Set up test database
   - Add integration tests
   - Implement test factories

3. **Monitoring & Logging**
   - Set up structured logging
   - Add performance monitoring
   - Implement error tracking

### Low Priority
1. **Documentation**
   - Add API documentation
   - Create deployment guide
   - Document database schema
   - Add code documentation

2. **Frontend Development**
   - Implement UI components
   - Add state management
   - Create responsive layouts
   - Implement error handling

3. **DevOps**
   - Set up CI/CD pipeline
   - Create Docker compose setup
   - Add health checks
   - Configure backup system

## Technical Debt & Considerations
- Need to implement proper tenant-user association checks
- Add more comprehensive error handling
- Implement proper logging system
- Add database migrations
- Set up proper development/staging/production environments
- Implement proper backup and restore procedures

## API Endpoints

### Implemented
- `/api/v1/login/access-token`: Authentication
- `/api/v1/logout`: Session management
- `/api/v1/seo/tenants/`: Tenant management
- `/api/v1/seo/projects/`: Project management
- `/api/v1/seo/tracked-pages/`: Page tracking
- `/api/v1/seo/briefs/`: SEO brief management

### To Be Implemented
- Tenant user management endpoints
- Analytics endpoints
- Batch operations
- Export/import functionality
- Webhook support

## Performance Considerations
- Implement database query optimization
- Add proper indexing
- Set up caching strategy
- Configure connection pooling
- Implement proper pagination
- Add request/response compression

## Security Checklist
- [x] JWT implementation
- [x] Password hashing
- [x] Rate limiting structure
- [ ] Complete rate limiting implementation
- [ ] API key management
- [ ] Security headers
- [ ] Input sanitization
- [ ] Output encoding
- [ ] CSRF protection
- [ ] Security scanning 