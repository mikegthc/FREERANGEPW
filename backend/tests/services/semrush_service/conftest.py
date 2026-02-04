"""Fixtures for SemrushService tests.

This module provides shared fixtures for all SemrushService test modules. Common fixtures (semrush_service_real_mode,
mock_semrush_service, etc.) are defined in tests/fixtures/services.py and automatically available.
"""

# Re-export URL constants and response builders from top-level fixtures
# so tests can import them from this conftest
from tests.fixtures.services import (
    SEMRUSH_API_URL,
    make_semrush_error_response,
    make_semrush_keyword_csv_response,
)

__all__ = [
    "SEMRUSH_API_URL",
    "make_semrush_keyword_csv_response",
    "make_semrush_error_response",
]
