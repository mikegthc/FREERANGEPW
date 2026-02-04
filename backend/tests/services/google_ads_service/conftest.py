"""Fixtures for GoogleAdsService tests.

This module provides shared fixtures for all GoogleAdsService test modules. Since GoogleAdsService uses the Google Ads
SDK (not HTTP), we mock the client and its services directly rather than using respx for HTTP mocking.
"""

import base64
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState


# ============================================================================
# Credential Functions
# ============================================================================


def make_google_ads_credentials(
    json_key_base64: str | None = None,
    impersonated_email: str = "test@example.com",
    developer_token: str = "test-developer-token",
    login_customer_id: str = "123-456-7890",
    customer_id: str = "1234567890",
) -> dict[str, str]:
    """Create mock Google Ads credentials.

    Args:
        json_key_base64: Base64-encoded JSON key. If None, creates a valid mock key.
        impersonated_email: Email for service account impersonation.
        developer_token: Google Ads API developer token.
        login_customer_id: Manager account customer ID.
        customer_id: Target customer ID.

    Returns:
        Dictionary with all credential fields.
    """
    if json_key_base64 is None:
        mock_json_key = {
            "type": "service_account",
            "project_id": "test-project",
            "private_key_id": "test-key-id",
            "private_key": "test",
            "client_email": "test@test-project.iam.gserviceaccount.com",
            "client_id": "123456789",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
        json_key_base64 = base64.b64encode(json.dumps(mock_json_key).encode()).decode()

    return {
        "json_key_base64": json_key_base64,
        "impersonated_email": impersonated_email,
        "developer_token": developer_token,
        "login_customer_id": login_customer_id,
        "customer_id": customer_id,
    }


# ============================================================================
# Credential Fixtures
# ============================================================================


@pytest.fixture
def valid_google_ads_credentials() -> dict[str, str]:
    """Create valid mock Google Ads credentials."""
    return make_google_ads_credentials()


@pytest.fixture
def invalid_base64_credentials() -> dict[str, str]:
    """Create credentials with invalid base64 JSON key."""
    return make_google_ads_credentials(json_key_base64="not-valid-base64!!!")


@pytest.fixture
def invalid_json_credentials() -> dict[str, str]:
    """Create credentials with valid base64 but invalid JSON."""
    invalid_json = base64.b64encode(b"this is not json").decode()
    return make_google_ads_credentials(json_key_base64=invalid_json)


@pytest.fixture
def missing_credentials() -> dict[str, str | None]:
    """Create credentials with missing required fields."""
    return {
        "json_key_base64": None,
        "impersonated_email": None,
        "developer_token": None,
        "login_customer_id": None,
        "customer_id": None,
    }


# ============================================================================
# Circuit Breaker Fixtures
# ============================================================================


@pytest.fixture
def closed_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in CLOSED state."""
    cb = CircuitBreaker(
        name="test-google-ads-closed",
        failure_threshold=5,
        recovery_timeout=60,
        timeout=60.0,
    )
    cb._state = CircuitState.CLOSED
    return cb


@pytest.fixture
def open_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in OPEN state."""
    cb = CircuitBreaker(
        name="test-google-ads-open",
        failure_threshold=1,
        recovery_timeout=300,
        timeout=60.0,
    )
    cb._state = CircuitState.OPEN
    cb._last_failure_time = 999999999999.0  # Far in the future to keep it open
    return cb


@pytest.fixture
def half_open_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in HALF_OPEN state."""
    cb = CircuitBreaker(
        name="test-google-ads-halfopen",
        failure_threshold=1,
        recovery_timeout=0,
        timeout=60.0,
    )
    cb._state = CircuitState.HALF_OPEN
    return cb


# ============================================================================
# Mock Google Ads Client Fixtures
# ============================================================================


@pytest.fixture
def mock_google_ads_client() -> MagicMock:
    """Create a mock GoogleAdsClient."""
    client = MagicMock()

    # Mock enums
    client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH_AND_PARTNERS = "GOOGLE_SEARCH_AND_PARTNERS"

    # Mock get_type for request objects
    def mock_get_type(type_name: str) -> MagicMock:
        if type_name == "GenerateKeywordIdeasRequest":
            request = MagicMock()
            request.geo_target_constants = []
            request.keyword_seed = MagicMock()
            request.keyword_seed.keywords = MagicMock()
            request.keyword_seed.keywords.extend = MagicMock()
            request.url_seed = MagicMock()
            request.keyword_and_url_seed = MagicMock()
            request.keyword_and_url_seed.keywords = []
            return request
        elif type_name == "GenerateKeywordHistoricalMetricsRequest":
            request = MagicMock()
            request.keywords = []
            request.geo_target_constants = []
            return request
        return MagicMock()

    client.get_type = MagicMock(side_effect=mock_get_type)

    return client


@pytest.fixture
def mock_keyword_plan_idea_service() -> MagicMock:
    """Create a mock KeywordPlanIdeaService."""
    service = MagicMock()
    service.generate_keyword_ideas = MagicMock()
    service.generate_keyword_historical_metrics = MagicMock()
    return service


@pytest.fixture
def mock_google_ads_service_client() -> MagicMock:
    """Create a mock GoogleAdsServiceClient."""
    service = MagicMock()
    service.search = MagicMock()
    service.language_constant_path = MagicMock(return_value="languageConstants/1001")
    return service


# ============================================================================
# Response Builder Functions
# ============================================================================


def make_keyword_idea_result(
    text: str = "test keyword",
    avg_monthly_searches: int = 1000,
    competition: str = "MEDIUM",
    competition_index: int = 50,
    low_top_of_page_bid_micros: int = 1000000,
    high_top_of_page_bid_micros: int = 5000000,
) -> MagicMock:
    """Create a mock keyword idea result.

    Args:
        text: Keyword text.
        avg_monthly_searches: Average monthly search volume.
        competition: Competition level (LOW, MEDIUM, HIGH).
        competition_index: Competition index 0-100.
        low_top_of_page_bid_micros: Low bid in micros.
        high_top_of_page_bid_micros: High bid in micros.

    Returns:
        Mock object matching KeywordPlanIdeaService result structure.
    """
    result = MagicMock()
    result.text = text
    result.keyword_idea_metrics = MagicMock()
    result.keyword_idea_metrics.avg_monthly_searches = avg_monthly_searches
    result.keyword_idea_metrics.competition = competition
    result.keyword_idea_metrics.competition_index = competition_index
    result.keyword_idea_metrics.low_top_of_page_bid_micros = low_top_of_page_bid_micros
    result.keyword_idea_metrics.high_top_of_page_bid_micros = high_top_of_page_bid_micros
    return result


def make_keyword_ideas_pager(
    results: list[MagicMock] | None = None,
) -> MagicMock:
    """Create a mock GenerateKeywordIdeasPager.

    Args:
        results: List of keyword idea results. If None, creates default results.

    Returns:
        Mock pager that iterates over results.
    """
    if results is None:
        results = [
            make_keyword_idea_result(text="insurance quotes", avg_monthly_searches=10000),
            make_keyword_idea_result(text="cheap insurance", avg_monthly_searches=8000),
        ]

    pager = MagicMock()
    pager.__iter__ = MagicMock(return_value=iter(results))
    return pager


def make_historical_metrics_result(
    text: str = "test keyword",
    avg_monthly_searches: int | None = 1000,
) -> MagicMock:
    """Create a mock historical metrics result row.

    Args:
        text: Keyword text.
        avg_monthly_searches: Average monthly searches (None for no data).

    Returns:
        Mock object matching GenerateKeywordHistoricalMetricsResponse.results structure.
    """
    result = MagicMock()
    result.text = text
    result.keyword_metrics = MagicMock()
    result.keyword_metrics.avg_monthly_searches = avg_monthly_searches
    return result


def make_historical_metrics_response(
    keywords: list[tuple[str, int | None]] | None = None,
) -> MagicMock:
    """Create a mock GenerateKeywordHistoricalMetricsResponse.

    Args:
        keywords: List of (keyword, volume) tuples. If None, creates default results.

    Returns:
        Mock response with results attribute.
    """
    if keywords is None:
        keywords = [
            ("test keyword", 1000),
            ("another keyword", 500),
        ]

    response = MagicMock()
    response.results = [
        make_historical_metrics_result(text=kw, avg_monthly_searches=vol)
        for kw, vol in keywords
    ]
    return response


def make_geo_target_constant_row(
    resource_name: str = "geoTargetConstants/2276",
    country_code: str = "DE",
    name: str = "Germany",
    target_type: str = "Country",
    status: str = "ENABLED",
) -> MagicMock:
    """Create a mock geo target constant row.

    Args:
        resource_name: The resource name for the geo target.
        country_code: Two-letter country code.
        name: Country name.
        target_type: Target type (Country, Region, etc.).
        status: Status (ENABLED, etc.).

    Returns:
        Mock row matching Google Ads API geo_target_constant structure.
    """
    row = MagicMock()
    row.geo_target_constant = MagicMock()
    row.geo_target_constant.resource_name = resource_name
    row.geo_target_constant.country_code = country_code
    row.geo_target_constant.name = name
    row.geo_target_constant.target_type = target_type
    row.geo_target_constant.status = status
    return row


def make_language_constant_row(
    language_id: int = 1001,
    code: str = "de",
    name: str = "German",
    resource_name: str = "languageConstants/1001",
) -> MagicMock:
    """Create a mock language constant row.

    Args:
        language_id: The language ID.
        code: Two-letter language code.
        name: Language name.
        resource_name: The resource name.

    Returns:
        Mock row matching Google Ads API language_constant structure.
    """
    row = MagicMock()
    row.language_constant = MagicMock()
    row.language_constant.id = language_id
    row.language_constant.code = code
    row.language_constant.name = name
    row.language_constant.resource_name = resource_name
    return row


# ============================================================================
# Service Fixture with Mock Client
# ============================================================================


@pytest.fixture
def google_ads_service_with_mock_client(
    mock_google_ads_client: MagicMock,
    closed_circuit_breaker: CircuitBreaker,
) -> Any:
    """Create GoogleAdsService with mocked client and closed circuit breaker."""
    from src.app.services.google_ads_service import GoogleAdsService

    service = object.__new__(GoogleAdsService)
    service.client = mock_google_ads_client
    service.circuit_breaker = closed_circuit_breaker
    return service


# ============================================================================
# Re-exports for test modules
# ============================================================================

__all__ = [
    # Credential functions
    "make_google_ads_credentials",
    # Response builders
    "make_keyword_idea_result",
    "make_keyword_ideas_pager",
    "make_historical_metrics_result",
    "make_historical_metrics_response",
    "make_geo_target_constant_row",
    "make_language_constant_row",
]
