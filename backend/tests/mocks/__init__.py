"""Mock implementations for external services.

This package provides mock service implementations with realistic responses for testing without making actual API calls.
"""

from tests.mocks.services.google_ads_mock import MockGoogleAdsService
from tests.mocks.services.google_service_mock import MockGoogleService
from tests.mocks.services.openai_mock import MockAIService
from tests.mocks.services.semrush_mock import MockSemrushService
from tests.mocks.services.serpapi_mock import MockSerpService

__all__ = [
    "MockAIService",
    "MockSerpService",
    "MockSemrushService",
    "MockGoogleAdsService",
    "MockGoogleService",
]
