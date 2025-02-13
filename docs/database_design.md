# New Database Design

## Table of Models

| **Model** | **Field** | **Type** / **Example** | **What It's For** |
| --- | --- | --- | --- |
| **Tenant** | id (PK) | integer (auto-inc) | Primary key for the tenant. |
|  | name | string, e.g. `"Allianz OE"` | Friendly name of the tenant (the organization or client). |
|  | domain | string, e.g. `"allianz.com"` | The domain or identifier for the tenant. |
|  | is_deleted | boolean | Soft-delete indicator (e.g., if tenant is no longer active). |
| **User** | id (PK) | integer (auto-inc) | Primary key for the user. |
|  | email | string, e.g. `"alice@allianz.com"` | Contact email, used for authentication. |
|  | username | string, e.g. `"alice42"` | Publicly displayed user handle. |
|  | is_active | boolean | Whether the account is enabled. |
|  | is_superuser | boolean | Whether the user has elevated privileges. |
| **tenant_user** (join) | user_id (FK) | integer → `User.id` | Link to the user. |
|  | tenant_id (FK) | integer → `Tenant.id` | Link to the tenant. |
|  | role | string, e.g. `"admin"`, `"member"` | Role of the user within that tenant. |
| **Project** | id (PK) | integer (auto-inc) | PK for each project within a tenant. |
|  | tenant_id (FK) | integer → `Tenant.id` | Reference to the tenant that owns this project. |
|  | name | string, e.g. `"Blog Revamp"` | Human-readable name of the project. |
|  | description | text, e.g. `"SEO strategy for blog"` | More details about project scope. |
|  | is_deleted | boolean | Soft-delete if project is retired. |
| **Brief** | id (PK) | integer (auto-inc) | PK for each SEO brief. |
|  | project_id (FK) | integer → `Project.id` | Ties the brief to a project. |
|  | title | string, e.g. `"Car Insurance Optimization Brief"` | Title of the brief. |
|  | focus_keyword | string, e.g. `"car insurance quotes"` | The main keyword as plain text. |
|  | status | string, e.g. `"draft"`, `"in_progress"` | Lifecycle status of the brief. |
|  | priority | int, e.g. `1..5` | Priority level or urgency. |
|  | due_date | datetime | When the brief's tasks or deliverables are due. |
|  | brief_metadata | JSON | Extended or custom metadata (anything that doesn't fit standard columns). |
|  | is_deleted | boolean | Soft-delete if brief is no longer needed. |
| **Keyword** | id (PK) | integer (auto-inc) | PK for each global keyword. |
|  | keyword_text | string, e.g. `"car insurance quotes online"` | The literal text of the keyword. |
|  | language | string, e.g. `"en"`, `"de"` | Language code, e.g. "en" for English. |
|  | volume | int, e.g. `110000` | Search volume for that keyword. Could be periodically updated. |
|  | kd (Keyword Difficulty) | int, e.g. `67` | Difficulty index from external tool or your own scale. |
|  | score | float, e.g. `0.85` | Any normalized metric to gauge competitiveness, etc. |
|  | suggested | bool | Whether this keyword was suggested by the system. |
|  | ai_suggested | bool | Whether the keyword was recommended by an AI model. |
|  | competitor_usage | JSON | Possibly a summary of competitor usage stats. |
|  | source | string, e.g. `"semrush"`, `"genAI"` | Where the keyword data originated. |
| **BriefKeyword** | id (PK) | integer (auto-inc) | PK for bridging each Brief with extra keywords. |
|  | brief_id (FK) | integer → `Brief.id` | Which brief we're associating. |
|  | keyword_id (FK) | integer → `Keyword.id` | Which global keyword is referenced. |
|  | volume, kd, score (optional) | int, float | Could store a "snapshot in time" or local override of the global fields. |
|  | is_primary | bool | Whether this is a major or supporting keyword for that brief. |
| **TrackedPage** | id (PK) | integer (auto-inc) | PK for your own (in-house) web pages. |
|  | brief_id (FK) | integer → `Brief.id` | The brief that's optimizing this page. |
|  | main_url | string, e.g. `"<https://allianz.com/car-insurance>"` | Canonical URL of your page. |
|  | language | string, e.g. `"en"` | Language code of your page's content. |
|  | page_type | enum, e.g. `("product", "blog")` | Classification of the page (product page, blog article, etc.). |
|  | status | enum, e.g. `("active", "draft")` | State of the page within your tracking. |
|  | kpi_data | JSON | Extra KPI metrics about your page (CTR, bounce rate, etc.). |
|  | title | string, e.g. `"Car Insurance - Allianz"` | Title of your page. |
|  | description | text | Possibly meta description or internal note. |
|  | is_deleted | boolean | Soft-delete or archived. |
| **PageSnapshot** | id (PK) | integer (auto-inc) | PK for each snapshot record of your page. |
|  | tracked_page_id (FK) | integer → `TrackedPage.id` | Which page it's capturing. |
|  | scraped_at | datetime | When the snapshot was taken. |
|  | raw_html | text | The raw HTML from that point in time. |
|  | page_metadata | JSON | Possibly structured data, meta tags, or other extracted content. |
| **SerpQuery** | id (PK) | integer (auto-inc) | PK for a recorded search query event. |
|  | brief_id (FK) | integer → `Brief.id` | Ties the query to a brief. |
|  | query | string, e.g. `"best seo practices"` | The actual text of the SERP query. |
|  | location | string, e.g. `"US"`, `"DE"` | Geo-locale for the query, if relevant. |
|  | language | string, e.g. `"en"` | Query language. |
|  | device | string, e.g. `"mobile"`, `"desktop"` | Device context used. |
| **SerpEntry** | id (PK) | integer (auto-inc) | PK for a single SERP result. |
|  | serp_query_id (FK) | integer → `SerpQuery.id` | Link to the query. |
|  | competitor_page_id (FK) | integer → `CompetitorPage.id` | If we store that competitor page. |
|  | rank | int, e.g. `1..100` | Position in the SERP. |
|  | url | string | The actual link found in the SERP. |
|  | domain | string | The domain portion, e.g. `"competitor.com"`. |
|  | snippet | text | The meta description or snippet returned by Google. |
| **CompetitorPage** | id (PK) | integer (auto-inc) | PK for competitor pages we're tracking. |
|  | url | string | Canonical URL of the competitor's page. |
|  | domain | string | Domain portion (extract from the URL). |
|  | is_active | bool | Whether we actively track this competitor. |
|  | metadata | JSON | Additional competitor-level data. |
| **CompetitorSnapshot** | id (PK) | integer (auto-inc) | PK for each competitor page snapshot. |
|  | competitor_page_id (FK) | int → `CompetitorPage.id` | Which competitor page it's capturing. |
|  | scraped_at | datetime | When we crawled their page. |
|  | raw_html | text | The raw HTML from that competitor page. |
|  | page_metadata | JSON | Extracted structure, meta tags, etc. |
|  | **content_hash** | string (SHA-256) | **Fingerprint** of competitor's content at that time. |
| **CompetitorHeading** | id (PK) | integer (auto-inc) | PK for heading record in competitor's snapshot. |
|  | competitor_snapshot_id (FK) | int → `CompetitorSnapshot.id` | Which snapshot we extracted from. |
|  | level | int, e.g. `1..6` | H1=1, H2=2, etc. |
|  | text | string | The heading text. |
|  | position | int | The order in the content. |
| **CompetitorSnapshotKeyword** | id (PK) | integer (auto-inc) | Bridge table for competitor usage of a keyword. |
|  | competitor_snapshot_id (FK) | int → `CompetitorSnapshot.id` | Which snapshot. |
|  | keyword_id (FK) | int → `Keyword.id` | Which global keyword. |
|  | coverage_score | float | Some measure of how heavily the competitor used that term. |

# Structure

[https://www.mermaidchart.com/raw/b7bc7584-2ad7-465e-9bd2-2e22a5675ce8?theme=light&version=v0.1&format=svg](https://www.mermaidchart.com/raw/b7bc7584-2ad7-465e-9bd2-2e22a5675ce8?theme=light&version=v0.1&format=svg)