"""
Test script to verify service initialization.
"""

import sys
import unittest.mock as mock
# Add the backend directory to the Python path
sys.path.insert(0, './backend')

# Mock required modules
sys.modules['httpx'] = mock.MagicMock()
sys.modules['openai'] = mock.MagicMock()
sys.modules['httpx'].AsyncClient = mock.MagicMock()
sys.modules['httpx'].Timeout = mock.MagicMock()
sys.modules['httpx'].Limits = mock.MagicMock()
sys.modules['openai'].AsyncOpenAI = mock.MagicMock()

# Import services
from src.app.services.ai_service import AIService
from src.app.services.serp_service import SerpService
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import SemrushService

# Mock config settings
from src.app.core.config import settings
settings.OPENAI_API_KEY = "fake-openai-key"
settings.SERPAPI_KEY = "fake-serp-key"
settings.FIRECRAWL_API_KEY = "fake-firecrawl-key"
settings.SEMRUSH_API_KEY = "fake-semrush-key"
settings.MOCK_API = True
settings.PROMPT_FILE = "tests/data/prompts.json"

try:
    print("Testing AIService initialization...")
    worker_ctx = {"test": "context"}
    ai_service = AIService(worker_ctx=worker_ctx)
    print("  AIService initialized successfully!")
except Exception as e:
    print(f"  Error initializing AIService: {str(e)}")

try:
    print("\nTesting SerpService initialization...")
    serp_service = SerpService(worker_ctx=worker_ctx)
    print("  SerpService initialized successfully!")
except Exception as e:
    print(f"  Error initializing SerpService: {str(e)}")

try:
    print("\nTesting FirecrawlService initialization...")
    firecrawl_service = FirecrawlService(worker_ctx=worker_ctx)
    print("  FirecrawlService initialized successfully!")
except Exception as e:
    print(f"  Error initializing FirecrawlService: {str(e)}")

try:
    print("\nTesting SemrushService initialization...")
    semrush_service = SemrushService(worker_ctx=worker_ctx)
    print("  SemrushService initialized successfully!")
except Exception as e:
    print(f"  Error initializing SemrushService: {str(e)}")

print("\nService initialization tests complete.") 