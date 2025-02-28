import os
import json
from urllib.parse import urlparse
from typing import Dict, Any, Optional

def get_secret(secret_name: str) -> str:
    """Get secret from environment variable."""
    return os.getenv(secret_name, "")

def extract_domain(url: str) -> str:
    """Extract domain from URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc

async def get_url_performance_insight_ai(
    perf_table: str,
    focus_keyword: str,
    country: str,
    language: str
) -> str:
    """
    Generate AI insights for URL performance data.
    
    Args:
        perf_table: JSON string of performance metrics
        focus_keyword: The focus keyword
        country: Country code
        language: Language code
        
    Returns:
        AI-generated insights as a string
    """
    # This is a placeholder implementation
    # In a real implementation, this would call an AI service
    metrics = json.loads(perf_table)
    
    # Calculate some basic stats
    total_clicks = sum(m.get('clicks', 0) for m in metrics)
    total_impressions = sum(m.get('impressions', 0) for m in metrics)
    
    # Generate a simple insight
    if total_impressions == 0:
        return "No performance data available for analysis."
    
    ctr = (total_clicks / total_impressions) * 100
    
    if ctr < 1:
        insight = f"The page for keyword '{focus_keyword}' has a low click-through rate of {ctr:.2f}%. Consider improving your meta title and description to make them more compelling."
    elif ctr < 3:
        insight = f"The page for keyword '{focus_keyword}' has an average click-through rate of {ctr:.2f}%. There's room for improvement in your meta title and description."
    else:
        insight = f"The page for keyword '{focus_keyword}' has a good click-through rate of {ctr:.2f}%. Keep monitoring to maintain this performance."
    
    return insight 