"""Fixtures for SerpService tests.

This module provides shared fixtures for all SerpService test modules. Common fixtures (serp_service_real_mode,
mock_serp_service, etc.) are defined in tests/fixtures/services.py and automatically available.
"""

# Re-export URL constants and response builders from top-level fixtures
# so tests can import them from this conftest
from tests.fixtures.services import (
    SERPAPI_BASE_URL,
    make_serp_autocomplete_response,
    make_serp_error_response,
    make_serp_search_response,
)

__all__ = [
    "SERPAPI_BASE_URL",
    "make_serp_search_response",
    "make_serp_autocomplete_response",
    "make_serp_error_response",
]
