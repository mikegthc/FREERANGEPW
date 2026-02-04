"""Tests for GoogleAdsService.__init__ method.

Tests cover:
- Circuit breaker creation without worker_ctx
- Circuit breaker reuse from worker_ctx
- Missing credentials handling
- Invalid base64 credentials handling
- Invalid JSON credentials handling
- Circuit breaker configuration values
"""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.google_ads_service import (
    CIRCUIT_BREAKER_TIMEOUT,
    GoogleAdsService,
)


class TestInitializationCircuitBreaker:
    """Tests for circuit breaker initialization and configuration."""

    def test_init_without_worker_ctx_creates_circuit_breaker_with_correct_name(
        self,
    ) -> None:
        """Test that circuit breaker is created with name 'google-ads-api'."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            service = GoogleAdsService(worker_ctx=None)

            assert service.circuit_breaker.name == "google-ads-api"

    def test_init_with_worker_ctx_reuses_existing_circuit_breaker(
        self,
        closed_circuit_breaker: CircuitBreaker,
    ) -> None:
        """Test that initialization with worker_ctx reuses existing circuit breaker."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            worker_ctx: dict[str, Any] = {"google_ads_circuit": closed_circuit_breaker}

            service = GoogleAdsService(worker_ctx=worker_ctx)

            assert service.circuit_breaker is closed_circuit_breaker

    def test_init_with_empty_worker_ctx_creates_new_circuit_breaker(
        self,
    ) -> None:
        """Test that empty worker_ctx results in new circuit breaker creation."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            service = GoogleAdsService(worker_ctx={})

            assert service.circuit_breaker.name == "google-ads-api"


class TestInitializationCircuitBreakerConfiguration:
    """Tests for circuit breaker configuration values."""

    def test_init_circuit_breaker_has_failure_threshold_5(
        self,
    ) -> None:
        """Test that circuit breaker has failure_threshold=5."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            service = GoogleAdsService()

            assert service.circuit_breaker.failure_threshold == 5

    def test_init_circuit_breaker_has_recovery_timeout_60(
        self,
    ) -> None:
        """Test that circuit breaker has recovery_timeout=60."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            service = GoogleAdsService()

            assert service.circuit_breaker.recovery_timeout == 60

    def test_init_circuit_breaker_has_timeout_60_0(
        self,
    ) -> None:
        """Test that circuit breaker has timeout=60.0 (CIRCUIT_BREAKER_TIMEOUT)."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None  # Will fail early
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = "test@example.com"
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = "token"
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = "123"
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = "123"

        with patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}):
            service = GoogleAdsService()

            assert service.circuit_breaker.timeout == CIRCUIT_BREAKER_TIMEOUT
            assert service.circuit_breaker.timeout == 60.0


class TestInitializationMissingCredentials:
    """Tests for missing credentials handling."""

    @pytest.mark.parametrize(
        ("missing_field", "expected_log_message"),
        [
            ("json_key_base64", "GOOGLE_ADS_JSON_KEY_BASE64"),
            ("impersonated_email", "GOOGLE_ADS_IMPERSONATED_EMAIL"),
            ("developer_token", "GOOGLE_ADS_DEVELOPER_TOKEN"),
            ("login_customer_id", "GOOGLE_ADS_LOGIN_CUSTOMER_ID"),
        ],
        ids=["missing_json_key", "missing_email", "missing_token", "missing_login_id"],
    )
    def test_init_missing_credential_logs_error(
        self,
        valid_google_ads_credentials: dict[str, str],
        missing_field: str,
        expected_log_message: str,
    ) -> None:
        """Test that missing credential logs error."""
        creds = valid_google_ads_credentials.copy()
        creds[missing_field] = None

        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = creds.get("json_key_base64")
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = creds.get("impersonated_email")
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = creds.get("developer_token")
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = creds.get("login_customer_id")
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = creds.get("customer_id")

        with (
            patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}),
            patch("src.app.services.google_ads_service.logger") as mock_logger,
        ):
            GoogleAdsService()

            # Verify error was logged with the missing field name
            error_calls = [str(call) for call in mock_logger.error.call_args_list]
            assert any(expected_log_message in call for call in error_calls)

    def test_init_all_credentials_missing_logs_all_missing_fields(
        self,
    ) -> None:
        """Test that all missing credentials are logged."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = None
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = None
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = None
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = None
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = None

        with (
            patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}),
            patch("src.app.services.google_ads_service.logger") as mock_logger,
        ):
            GoogleAdsService()

            # Find the call that logs missing credentials
            error_calls = [str(call) for call in mock_logger.error.call_args_list]
            missing_log = next(
                (call for call in error_calls if "Missing credentials:" in call),
                None,
            )
            assert missing_log is not None
            assert "GOOGLE_ADS_JSON_KEY_BASE64" in missing_log
            assert "GOOGLE_ADS_IMPERSONATED_EMAIL" in missing_log
            assert "GOOGLE_ADS_DEVELOPER_TOKEN" in missing_log
            assert "GOOGLE_ADS_LOGIN_CUSTOMER_ID" in missing_log


class TestInitializationInvalidCredentials:
    """Tests for invalid credentials handling."""

    def test_init_invalid_base64_credentials_logs_error(
        self,
        invalid_base64_credentials: dict[str, str],
    ) -> None:
        """Test that invalid base64 credentials log error."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = invalid_base64_credentials["json_key_base64"]
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = invalid_base64_credentials["impersonated_email"]
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = invalid_base64_credentials["developer_token"]
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = invalid_base64_credentials["login_customer_id"]
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = invalid_base64_credentials["customer_id"]

        with (
            patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}),
            patch("src.app.services.google_ads_service.logger") as mock_logger,
        ):
            GoogleAdsService()

            error_calls = [str(call) for call in mock_logger.error.call_args_list]
            assert any("Invalid base64 or JSON format" in call for call in error_calls)

    def test_init_valid_base64_invalid_json_credentials_logs_error(
        self,
        invalid_json_credentials: dict[str, str],
    ) -> None:
        """Test that valid base64 with invalid JSON logs error."""
        mock_settings = MagicMock()
        mock_settings.GOOGLE_ADS_JSON_KEY_BASE64 = invalid_json_credentials["json_key_base64"]
        mock_settings.GOOGLE_ADS_IMPERSONATED_EMAIL = invalid_json_credentials["impersonated_email"]
        mock_settings.GOOGLE_ADS_DEVELOPER_TOKEN = invalid_json_credentials["developer_token"]
        mock_settings.GOOGLE_ADS_LOGIN_CUSTOMER_ID = invalid_json_credentials["login_customer_id"]
        mock_settings.GOOGLE_ADS_CUSTOMER_ID = invalid_json_credentials["customer_id"]

        with (
            patch.dict("sys.modules", {"src.app.core.config": MagicMock(settings=mock_settings)}),
            patch("src.app.services.google_ads_service.logger") as mock_logger,
        ):
            GoogleAdsService()

            error_calls = [str(call) for call in mock_logger.error.call_args_list]
            assert any("Invalid base64 or JSON format" in call for call in error_calls)
