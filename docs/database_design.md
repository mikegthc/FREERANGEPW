# New Database Design

## Table of Models

| **Model** | **Field** | **Type** / **Example** | **What It's For** | **Status** |
| --- | --- | --- | --- | --- |
| **Tenant** ✅ | id (PK) | integer (auto-inc) | Primary key for the tenant. | Implemented |
|  | name | string, e.g. `"Allianz OE"` | Friendly name of the tenant (the organization or client). | Implemented |
|  | domain | string, e.g. `"allianz.com"` | The domain or identifier for the tenant. | Implemented |
|  | is_deleted | boolean | Soft-delete indicator (e.g., if tenant is no longer active). | Implemented |
| **User** ✅ | id (PK) | integer (auto-inc) | Primary key for the user. | Implemented |
|  | email | string, e.g. `"alice@allianz.com"` | Contact email, used for authentication. | Implemented |
|  | username | string, e.g. `"alice42"` | Publicly displayed user handle. | Implemented |
|  | is_active | boolean | Whether the account is enabled. | Implemented |
|  | is_superuser | boolean | Whether the user has elevated privileges. | Implemented |
| **tenant_user** (join) ✅ | user_id (FK) | integer → `User.id` | Link to the user. | Implemented |
|  | tenant_id (FK) | integer → `Tenant.id` | Link to the tenant. | Implemented |
|  | role | string, e.g. `"admin"`, `"member"` | Role of the user within that tenant. | Implemented |
| **Project** ✅ | id (PK) | integer (auto-inc) | PK for each project within a tenant. | Implemented |
|  | tenant_id (FK) | integer → `Tenant.id` | Reference to the tenant that owns this project. | Implemented |
|  | name | string, e.g. `"Blog Revamp"` | Human-readable name of the project. | Implemented |
|  | description | text, e.g. `"SEO strategy for blog"` | More details about project scope. | Implemented |
|  | is_deleted | boolean | Soft-delete if project is retired. | Implemented |
| **Brief** ✅ | id (PK) | integer (auto-inc) | PK for each SEO brief. | Implemented |
|  | project_id (FK) | integer → `Project.id` | Ties the brief to a project. | Implemented |
|  | title | string, e.g. `"Car Insurance Optimization Brief"` | Title of the brief. | Implemented |
|  | focus_keyword | string, e.g. `"car insurance quotes"` | The main keyword as plain text. | Implemented |
|  | status | string, e.g. `"draft"`, `"in_progress"` | Lifecycle status of the brief. | Implemented |
|  | priority | int, e.g. `1..5` | Priority level or urgency. | Implemented |
|  | due_date | datetime | When the brief's tasks or deliverables are due. | Implemented |
|  | brief_metadata | JSON | Extended or custom metadata (anything that doesn't fit standard columns). | Implemented |
|  | is_deleted | boolean | Soft-delete if brief is no longer needed. | Implemented |
| **Keyword** ✅ | id (PK) | integer (auto-inc) | PK for each global keyword. | Implemented |
|  | keyword_text | string, e.g. `"car insurance quotes online"` | The literal text of the keyword. | Implemented |
|  | language | string, e.g. `"en"`, `"de"` | Language code, e.g. "en" for English. | Implemented |
|  | volume | int, e.g. `110000` | Search volume for that keyword. Could be periodically updated. | Implemented |
|  | kd (Keyword Difficulty) | int, e.g. `67` | Difficulty index from external tool or your own scale. | Implemented |
|  | score | float, e.g. `0.85` | Any normalized metric to gauge competitiveness, etc. | Implemented |
|  | suggested | bool | Whether this keyword was suggested by the system. | Implemented |
|  | ai_suggested | bool | Whether the keyword was recommended by an AI model. | Implemented |
|  | competitor_usage | JSON | Possibly a summary of competitor usage stats. | Implemented |
|  | source | string, e.g. `"semrush"`, `"genAI"` | Where the keyword data originated. | Implemented |
| **BriefKeyword** ✅ | id (PK) | integer (auto-inc) | PK for bridging each Brief with extra keywords. | Implemented |
|  | brief_id (FK) | integer → `Brief.id` | Which brief we're associating. | Implemented |
|  | keyword_id (FK) | integer → `Keyword.id` | Which global keyword is referenced. | Implemented |
|  | volume, kd, score (optional) | int, float | Could store a "snapshot in time" or local override of the global fields. | Implemented |
|  | is_primary | bool | Whether this is a major or supporting keyword for that brief. | Implemented |
| **TrackedPage** ✅ | id (PK) | integer (auto-inc) | PK for your own (in-house) web pages. | Implemented |
|  | brief_id (FK) | integer → `Brief.id` | The brief that's optimizing this page. | Implemented |
|  | main_url | string, e.g. `"<https://allianz.com/car-insurance>"` | Canonical URL of your page. | Implemented |
|  | language | string, e.g. `"en"` | Language code of your page's content. | Implemented |
|  | page_type | enum, e.g. `("product", "blog")` | Classification of the page (product page, blog article, etc.). | Implemented |
|  | status | enum, e.g. `("active", "draft")` | State of the page within your tracking. | Implemented |
|  | kpi_data | JSON | Extra KPI metrics about your page (CTR, bounce rate, etc.). | Implemented |
|  | title | string, e.g. `"Car Insurance - Allianz"` | Title of your page. | Implemented |
|  | description | text | Possibly meta description or internal note. | Implemented |
|  | is_deleted | boolean | Soft-delete or archived. | Implemented |
| **PageSnapshot** ✅ | id (PK) | integer (auto-inc) | PK for each snapshot record of your page. | Implemented |
|  | tracked_page_id (FK) | integer → `TrackedPage.id` | Which page it's capturing. | Implemented |
|  | scraped_at | datetime | When the snapshot was taken. | Implemented |
|  | raw_html | text | The raw HTML from that point in time. | Implemented |
|  | page_metadata | JSON | Possibly structured data, meta tags, or other extracted content. | Implemented |
| **SerpQuery** ✅ | id (PK) | integer (auto-inc) | PK for a recorded search query event. | Implemented |
|  | brief_id (FK) | integer → `Brief.id` | Ties the query to a brief. | Implemented |
|  | query | string, e.g. `"best seo practices"` | The actual text of the SERP query. | Implemented |
|  | location | string, e.g. `"US"`, `"DE"` | Geo-locale for the query, if relevant. | Implemented |
|  | language | string, e.g. `"en"` | Query language. | Implemented |
|  | device | string, e.g. `"mobile"`, `"desktop"` | Device context used. | Implemented |
| **SerpEntry** ✅ | id (PK) | integer (auto-inc) | PK for a single SERP result. | Implemented |
|  | serp_query_id (FK) | integer → `SerpQuery.id` | Link to the query. | Implemented |
|  | competitor_page_id (FK) | integer → `CompetitorPage.id` | If we store that competitor page. | Implemented |
|  | rank | int, e.g. `1..100` | Position in the SERP. | Implemented |
|  | url | string | The actual link found in the SERP. | Implemented |
|  | domain | string | The domain portion, e.g. `"competitor.com"`. | Implemented |
|  | snippet | text | The meta description or snippet returned by Google. | Implemented |
| **CompetitorPage** ✅ | id (PK) | integer (auto-inc) | PK for competitor pages we're tracking. | Implemented |
|  | url | string | Canonical URL of the competitor's page. | Implemented |
|  | domain | string | Domain portion (extract from the URL). | Implemented |
|  | is_active | bool | Whether we actively track this competitor. | Implemented |
|  | metadata | JSON | Additional competitor-level data. | Implemented |
| **CompetitorSnapshot** ✅ | id (PK) | integer (auto-inc) | PK for each competitor page snapshot. | Implemented |
|  | competitor_page_id (FK) | int → `CompetitorPage.id` | Which competitor page it's capturing. | Implemented |
|  | scraped_at | datetime | When we crawled their page. | Implemented |
|  | raw_html | text | The raw HTML from that competitor page. | Implemented |
|  | page_metadata | JSON | Extracted structure, meta tags, etc. | Implemented |
|  | **content_hash** | string (SHA-256) | **Fingerprint** of competitor's content at that time. | Implemented |
| **CompetitorHeading** ✅ | id (PK) | integer (auto-inc) | PK for heading record in competitor's snapshot. | Implemented |
|  | competitor_snapshot_id (FK) | int → `CompetitorSnapshot.id` | Which snapshot we extracted from. | Implemented |
|  | level | int, e.g. `1..6` | H1=1, H2=2, etc. | Implemented |
|  | text | string | The heading text. | Implemented |
|  | position | int | The order in the content. | Implemented |
| **CompetitorSnapshotKeyword** ✅ | id (PK) | integer (auto-inc) | Bridge table for competitor usage of a keyword. | Implemented |
|  | competitor_snapshot_id (FK) | int → `CompetitorSnapshot.id` | Which snapshot. | Implemented |
|  | keyword_id (FK) | int → `Keyword.id` | Which global keyword. | Implemented |
|  | coverage_score | float | Some measure of how heavily the competitor used that term. | Implemented |

# Structure

[https://www.mermaidchart.com/raw/b7bc7584-2ad7-465e-9bd2-2e22a5675ce8?theme=light&version=v0.1&format=svg](https://www.mermaidchart.com/raw/b7bc7584-2ad7-465e-9bd2-2e22a5675ce8?theme=light&version=v0.1&format=svg)

# Implementation Status

✅ All database models have been implemented and tested
✅ All relationships between models are properly defined
✅ All necessary indexes are in place
✅ All CRUD operations are implemented and tested
✅ All models follow the defined user tracking rules (only up to Brief level)
✅ All necessary migrations are in place
✅ All models have proper validation through Pydantic schemas