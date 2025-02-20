# Brief Detail Page Testing TODO

## Overview
This document outlines the test cases needed to verify the brief detail page functionality, ensuring all frontend requirements are met and data flows correctly through the system.

## Test Script Structure
The test script (`test_brief_detail.py`) should follow a similar pattern to `test_happy_path_business.py` but focus on:
1. Creating a brief with all sections
2. Testing all section endpoints
3. Verifying section text updates
4. Testing section visibility toggles
5. Validating template usage

## Required Test Cases

### 1. Brief Creation & Initial State
- [ ] Create test brief with all required fields
- [ ] Verify brief creation with templates
- [ ] Check all sections are created with correct templates
- [ ] Validate initial section visibility states
- [ ] Confirm template language matches brief language

### 2. Section Content Tests
- [ ] Test GET `/api/documents/{id}/overview`
  - Verify section_text
  - Check display status
  - Validate metadata fields
  - Test template rendering

- [ ] Test GET `/api/documents/{id}/performance`
  - Verify section_text
  - Check display status
  - Validate metrics structure
  - Test insights field

- [ ] Test GET `/api/documents/{id}/keyword_analysis`
  - Verify section_text
  - Check display status
  - Test keyword suggestions
  - Validate placement suggestions

- [ ] Test GET `/api/documents/{id}/competitor_analysis`
  - Verify section_text
  - Check display status
  - Test competitor list
  - Validate competitor metrics

- [ ] Test GET `/api/documents/{id}/seo_structure`
  - Verify section_text
  - Check display status
  - Test heading structure
  - Validate meta information

- [ ] Test GET `/api/documents/{id}/content_analysis`
  - Verify section_text
  - Check display status
  - Test content metrics
  - Validate suggestions

### 3. Section Update Tests
- [ ] Test PUT `/api/documents/{id}/section_text`
  - Update each section type
  - Verify content persistence
  - Test markdown formatting
  - Validate template preservation

- [ ] Test PUT `/api/documents/{id}/section_display`
  - Toggle visibility for each section
  - Verify state persistence
  - Test multiple toggles
  - Validate frontend sync

### 4. Template Integration Tests
- [ ] Verify template application on section creation
- [ ] Test template language matching
- [ ] Validate template updates
- [ ] Check template fallbacks

### 5. Error Handling Tests
- [ ] Test invalid section updates
- [ ] Verify error responses
- [ ] Test missing section handling
- [ ] Validate error message format

### 6. Performance Tests
- [ ] Test concurrent section updates
- [ ] Verify response times
- [ ] Test large content updates
- [ ] Validate caching behavior

## Implementation Notes

### Test Data Requirements
```python
TEST_BRIEF = {
    "title": "Test Brief for Detail Page",
    "description": "Testing all brief detail page functionality",
    "status": "draft",
    "priority": 1,
    "focus_keyword": "test keyword",
    "country": "DE",
    "language": "DE",
    "sections": {
        "overview": {
            "display": True,
            "content": "# Overview\nTest content"
        },
        "performance": {
            "display": True,
            "content": "# Performance\nTest metrics"
        },
        "keyword_analysis": {
            "display": True,
            "content": "# Keyword Analysis\nTest keywords"
        },
        "competitor_analysis": {
            "display": True,
            "content": "# Competitor Analysis\nTest competitors"
        },
        "seo_structure": {
            "display": True,
            "content": "# SEO Structure\nTest structure"
        },
        "content_analysis": {
            "display": True,
            "content": "# Content Analysis\nTest analysis"
        }
    }
}
```

### Expected Response Structures
```python
# Section response structure
class BriefSectionResponse:
    section_text: str
    display: bool
    metadata: dict  # Section-specific metadata

# Error response structure
class ErrorResponse:
    status_code: int
    message: str
    details: Optional[dict]
```

### Test Script Organization
1. Setup functions (login, brief creation)
2. Section-specific test functions
3. Update test functions
4. Error test functions
5. Performance test functions
6. Cleanup functions

## Success Criteria
- All test cases pass
- Response times within acceptable range
- Error handling works correctly
- Template system functions properly
- Section updates persist correctly
- Frontend contract maintained

## Next Steps
1. Implement test script following this structure
2. Add logging for all test cases
3. Create test data fixtures
4. Add performance benchmarks
5. Document test results 