**Product Requirements Document (Short Version)**

**Feature Name:**
"AI Insights Storage in Brief-Related Tables"

---

### 1. Purpose & Overview
We want to store and retrieve AI-generated summaries and insights in various tables tied to a marketing brief. Specifically, each brief's competitor relationship, tracked page, and performance data should have the option to include AI insights (e.g., language-specific summaries, highlights, or recommendations).

---

### 2. Scope & Requirements

1. **AI Insights Column**  
   - **Location**:  
     - `BriefCompetitor` table: `ai_insights` JSON column  
     - `TrackedPage` table: `ai_insights` JSON column  
     - `PerformanceMetrics` table: `ai_insights` JSON column  
   - **Structure**:  
     ```json
     {
       "language": "en",
       "summary": "AI-generated summary text",
       "analysis": { "details": "..." }
     }
     ```
   - **Usage**: Must store the text summary, plus optional advanced analysis objects.

2. **Data Origin**  
   - Populated by the AI service calls (OpenAI or similar) in background tasks. 
   - Called from an orchestration layer (e.g., `process_brief`, or dedicated ARQ tasks).

3. **API & Access**  
   - Must be retrievable from existing endpoints (or new endpoints as needed).  
   - Support read/write of the JSON fields via typical CRUD flows.

4. **Migrations**  
   - Database changes must be migrated via Alembic. 
   - No existing data is lost or overwritten; columns default to `NULL` if no insights exist.

5. **Performance & Constraints**  
   - JSON size: typical usage < 20KB. 
   - No immediate changes in performance queries; normal indexes remain unchanged.

6. **Error Handling**  
   - Fail gracefully if AI service is unavailable.  
   - AI columns remain null if generation fails.

---

### 3. Success Criteria

- **Columns Available**: Migrations and code reflect new `ai_insights` JSON columns.  
- **Populated Data**: Worker tasks successfully create and store AI summaries.  
- **Visibility**: API calls can retrieve these fields in standard or dedicated endpoints.  
- **Backward Compatibility**: Existing records unaffected; new column defaults to `NULL`.


# Implementation Progress

## Completed Items

1. **Database Schema Updates**
   - Added `ai_insights` JSON column to `BriefCompetitor`, `TrackedPage`, and `PerformanceMetrics` tables
   - Completed Alembic migrations for the new columns

2. **AI Generation Worker Tasks**
   - Implemented `generate_performance_metrics_insights` function to generate insights for performance metrics data
   - Created a dedicated task chain that includes AI insight generation during brief processing
   - Updated `WorkerSettings` to register the new AI insight tasks

3. **Data Processing Tools**
   - Created `process_historical_insights.py` script to generate AI insights for historical data:
     - Processes performance metrics that don't have AI insights yet
     - Processes competitors that don't have AI insights yet
     - Handles validation and conversion of data formats for AI processing
   - Created troubleshooting tools (`check_competitor.py`, `check_ai_insights.py`) to monitor insight generation progress

4. **Error Handling & Validation**
   - Implemented robust error handling for AI service failures
   - Added validation for request objects with appropriate data type conversion
   - Fixed issues with invalid field access (like CompetitorPage content access)

5. **Frontend Integration**
   - Updated the document view page to display AI insights for:
     - Performance metrics (with collapsible detailed analysis sections)
     - Competitors (with collapsible detailed analysis sections) 
   - Added visual distinction between AI-generated insights and regular content
   - Implemented responsive UI with appropriate styling for AI insights sections

## Current Status

- **Performance Metrics Insights**: ✅ Working for all metrics (10/10 records successfully processed)
- **Competitor Insights**: ✅ Working for all competitors (6/6 records successfully processed)
- **Tracked Page Insights**: ✅ Working (insights generated for tracked page)
- **Frontend Display**: ✅ Implemented for Performance and Competitor sections

## Next Steps

1. **Enhancements**
   - Add a system to refresh AI insights when relevant data changes
   - Implement language-specific prompts for multilingual insights
   - Create a dedicated API endpoint for manually triggering insight generation

2. **Monitoring**
   - Add telemetry to track AI insight generation success rates
   - Implement logging for insight generation to help with debugging

3. **Documentation**
   - Create internal documentation on how the AI insights feature works
   - Add examples of AI insight responses for reference