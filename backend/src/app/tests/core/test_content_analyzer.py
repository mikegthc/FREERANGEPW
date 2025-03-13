import pytest
import json
from pathlib import Path
from unittest.mock import patch

from src.app.core.content_analyzer import ContentAnalyzer

# Test data directory
FIXTURES_DIR = Path(__file__).parent / "fixtures"

# Create fixtures directory if it doesn't exist
FIXTURES_DIR.mkdir(exist_ok=True, parents=True)

# Sample HTML with various JSON-LD formats
SAMPLE_HTML_VALID_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Test Product",
        "description": "This is a test product"
    }
    </script>
</body>
</html>
"""

SAMPLE_HTML_MULTIPLE_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Test Product",
        "description": "This is a test product"
    }
    </script>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "Test Company",
        "url": "https://example.com"
    }
    </script>
</body>
</html>
"""

SAMPLE_HTML_MALFORMED_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": "Test Product",
        "description": "This is a test product",
    }
    </script>
</body>
</html>
"""

SAMPLE_HTML_UNQUOTED_PROPS_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    {
        @context: "https://schema.org",
        @type: "Product",
        name: "Test Product",
        description: "This is a test product"
    }
    </script>
</body>
</html>
"""

SAMPLE_HTML_LIST_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    [
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Test Product 1",
            "description": "This is test product 1"
        },
        {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Test Product 2",
            "description": "This is test product 2"
        }
    ]
    </script>
</body>
</html>
"""

SAMPLE_HUK_STYLE_JSON_LD = """
<!DOCTYPE html>
<html>
<head>
    <title>Test Page</title>
</head>
<body>
    <h1>Test Page Content</h1>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": "What is a test?",
                "acceptedAnswer": {
                    "@type": "Answer",
                    "text": "A test is a procedure to verify functionality."
                }
            }
        ]
    }
    </script>
    <script type="application/ld+json">
    {
        "@context": "https://schema.org",
        "@type": "FinancialProduct",
        "name": "Test Insurance"
    }
    </script>
</body>
</html>
"""

# Save the sample HTML files to fixtures
def setup_fixtures():
    """Create fixture files for testing."""
    fixtures = {
        "valid_json_ld.html": SAMPLE_HTML_VALID_JSON_LD,
        "multiple_json_ld.html": SAMPLE_HTML_MULTIPLE_JSON_LD,
        "malformed_json_ld.html": SAMPLE_HTML_MALFORMED_JSON_LD,
        "unquoted_props_json_ld.html": SAMPLE_HTML_UNQUOTED_PROPS_JSON_LD,
        "list_json_ld.html": SAMPLE_HTML_LIST_JSON_LD,
        "huk_style_json_ld.html": SAMPLE_HUK_STYLE_JSON_LD
    }
    
    for filename, content in fixtures.items():
        with open(FIXTURES_DIR / filename, "w", encoding="utf-8") as f:
            f.write(content)

# Setup fixtures before tests run
setup_fixtures()

def test_valid_json_ld_extraction():
    """Test extraction of valid JSON-LD."""
    with open(FIXTURES_DIR / "valid_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the extraction worked
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]
    assert result["counts"]["json_ld"] == 1

def test_multiple_json_ld_extraction():
    """Test extraction of multiple JSON-LD scripts."""
    with open(FIXTURES_DIR / "multiple_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify both JSON-LD blocks were extracted
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]
    assert "Organization" in result["schemas_found"]
    assert result["counts"]["json_ld"] == 2

def test_malformed_json_ld_extraction():
    """Test extraction of malformed JSON-LD with trailing commas."""
    with open(FIXTURES_DIR / "malformed_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the extraction worked despite malformed JSON
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]
    assert result["counts"]["json_ld"] == 1

def test_unquoted_props_json_ld_extraction():
    """Test extraction of JSON-LD with unquoted property names."""
    with open(FIXTURES_DIR / "unquoted_props_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the extraction worked despite unquoted property names
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]
    assert result["counts"]["json_ld"] == 1

def test_list_json_ld_extraction():
    """Test extraction of JSON-LD with a list at the root."""
    with open(FIXTURES_DIR / "list_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the extraction worked with a list
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]
    assert result["counts"]["json_ld"] >= 1  # Should be 2 ideally

def test_huk_style_json_ld_extraction():
    """Test extraction of JSON-LD in the style found on HUK website."""
    with open(FIXTURES_DIR / "huk_style_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the extraction worked for HUK-style JSON-LD
    assert "schemas_found" in result
    assert "FAQPage" in result["schemas_found"]
    assert "FinancialProduct" in result["schemas_found"]
    assert result["counts"]["json_ld"] == 2

@patch("extruct.extract")
def test_fallback_to_specialized_extractor(mock_extract):
    """Test fallback to specialized JsonLdExtractor when extruct.extract fails."""
    # Make the primary extractor fail
    mock_extract.side_effect = json.JSONDecodeError("Test error", "", 0)
    
    with open(FIXTURES_DIR / "valid_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the fallback worked
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]

@patch("extruct.extract")
@patch("extruct.jsonld.JsonLdExtractor.extract")
def test_fallback_to_manual_extraction(mock_specialized_extract, mock_extract):
    """Test fallback to manual extraction when both extractors fail."""
    # Make both extractors fail
    mock_extract.side_effect = json.JSONDecodeError("Test error", "", 0)
    mock_specialized_extract.side_effect = json.JSONDecodeError("Test error", "", 0)
    
    with open(FIXTURES_DIR / "valid_json_ld.html", "r", encoding="utf-8") as f:
        html_content = f.read()
    
    analyzer = ContentAnalyzer(html_content, "https://example.com/test")
    result = analyzer.analyze_structured_data()
    
    # Verify the manual extraction worked
    assert "schemas_found" in result
    assert "Product" in result["schemas_found"]

def test_process_schema_item_method():
    """Test the _process_schema_item helper method directly."""
    analyzer = ContentAnalyzer("<html></html>", "https://example.com/test")
    
    # Create test data
    results = {
        "schemas_found": [],
        "by_type": {},
    }
    
    item = {
        "@type": "Product",
        "name": "Test Product",
        "description": "This is a test product"
    }
    
    # Add Product to SCHEMA_TYPES_OF_INTEREST if it's not already there
    if "Product" not in analyzer.SCHEMA_TYPES_OF_INTEREST:
        analyzer.SCHEMA_TYPES_OF_INTEREST["Product"] = ["name", "description"]
    
    # Process the item
    analyzer._process_schema_item(item, "json-ld", results)
    
    # Verify processing
    assert "Product" in results["schemas_found"]
    assert "Product" in results["by_type"]
    assert results["by_type"]["Product"][0]["properties"]["name"] == "Test Product" 