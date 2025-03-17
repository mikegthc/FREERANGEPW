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
