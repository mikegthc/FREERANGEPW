# AI Marketing Suite - Product Requirements Document (PRD)

## Project Overview
The AI Marketing Suite is a comprehensive platform designed to help manage and optimize SEO content across multiple tenants built for Allianz SE and their Operational entities in various countries. The system follows a hierarchical structure: Tenants → Briefs, allowing for organized content management and SEO optimization. The main persona is the SEO Manager who creates and manages SEO briefs for their respective tenants' content manager to implement the SEO recommendations. Each tenant is a separate organization with their own content and SEO requirements, and tracked pages. 

## Technical Stack

### Backend ✅
- **Framework**: FastAPI
- **Database**: PostgreSQL with SQLAlchemy
  - ✅ Async support via SQLAlchemy 2.0
  - ✅ SQLAdmin interface for database management, at /admin
  - ✅ Timezone-aware datetime handling
- **Authentication**: JWT
  - ✅ Access and refresh token mechanism with HTTP-only cookies
  - ✅ Token blacklisting for secure logout
  - ✅ Superuser authentication verified
- **Background Tasks**: ARQ with Redis
  - ✅ Graph-based execution model

### Frontend 🔄
- **Framework**: Nuxt.js
  - ✅ Shadcn/UI for beautiful, accessible components


# Todo list

## Priority 1

- [ ] allow scoring to be manipulated in frontend.
- [ ] allow reprocessing specific sections.
- [ ] calculate cosine similiarity as a scoring variable.
- [ ] Revert 1000 to 10,000 character for keyword extraction.
  
## Priority 2
- [ ] show failed urls in crawling.
- [ ] allow complete frontend management of keywords (full offloading keyword list).
