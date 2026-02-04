"""Tests for GoogleService.get_search_console_service method."""

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.google_service import GoogleService


class TestGetSearchConsoleServiceNoCredentials:
    """Tests for when credentials are missing."""

    @pytest.mark.asyncio
    async def test_no_settings_no_env_returns_none(self) -> None:
        """Returns None when no credentials in settings or environment."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = None

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch("src.app.services.google_service.os.getenv", return_value=None),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_empty_string_credentials_returns_none(self) -> None:
        """Returns None when credentials are empty string."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = ""

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch("src.app.services.google_service.os.getenv", return_value=None),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None


class TestGetSearchConsoleServiceSuccess:
    """Tests for successful service initialization."""

    @pytest.mark.asyncio
    async def test_valid_credentials_returns_service(
        self, valid_gsc_credentials: str
    ) -> None:
        """Returns service object when credentials are valid."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_service = MagicMock()
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ),
            patch(
                "src.app.services.google_service.build",
                return_value=mock_service,
            ),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is mock_service

    @pytest.mark.asyncio
    async def test_credentials_decoded_with_correct_scopes(
        self, valid_gsc_credentials: str
    ) -> None:
        """Credentials are created with correct scopes."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ) as mock_from_info,
            patch(
                "src.app.services.google_service.build",
                return_value=MagicMock(),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            await service.get_search_console_service()

        mock_from_info.assert_called_once()
        call_kwargs = mock_from_info.call_args.kwargs
        assert call_kwargs["scopes"] == [
            "https://www.googleapis.com/auth/webmasters",
            "https://www.googleapis.com/auth/webmasters.readonly",
        ]

    @pytest.mark.asyncio
    async def test_credentials_dict_passed_correctly(
        self, valid_gsc_credentials: str, valid_gsc_credentials_dict: dict[str, Any]
    ) -> None:
        """Decoded credentials dict is passed to from_service_account_info."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ) as mock_from_info,
            patch(
                "src.app.services.google_service.build",
                return_value=MagicMock(),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            await service.get_search_console_service()

        call_args = mock_from_info.call_args.args[0]
        assert call_args["type"] == valid_gsc_credentials_dict["type"]
        assert call_args["project_id"] == valid_gsc_credentials_dict["project_id"]
        assert call_args["client_email"] == valid_gsc_credentials_dict["client_email"]

    @pytest.mark.asyncio
    async def test_service_built_with_correct_params(
        self, valid_gsc_credentials: str
    ) -> None:
        """Build is called with correct service name and version."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ),
            patch(
                "src.app.services.google_service.build",
                return_value=MagicMock(),
            ) as mock_build,
        ):
            service = GoogleService(worker_ctx=None)
            await service.get_search_console_service()

        mock_build.assert_called_once_with(
            "searchconsole",
            "v1",
            credentials=mock_credentials.with_subject.return_value,
            cache_discovery=False,
        )

    @pytest.mark.asyncio
    async def test_credentials_delegated_to_correct_subject(
        self, valid_gsc_credentials: str
    ) -> None:
        """Credentials are delegated with correct subject email."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ),
            patch(
                "src.app.services.google_service.build",
                return_value=MagicMock(),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            await service.get_search_console_service()

        mock_credentials.with_subject.assert_called_once_with("om@digital-loop.com")


class TestGetSearchConsoleServiceErrors:
    """Tests for error handling."""

    @pytest.mark.asyncio
    async def test_invalid_json_credentials_returns_none(
        self, invalid_json_credentials: str
    ) -> None:
        """Returns None when credentials are not valid JSON."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = invalid_json_credentials

        with patch(
            "src.app.core.config.settings", mock_settings
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_invalid_base64_credentials_returns_none(self) -> None:
        """Returns None when credentials are not valid base64."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = "not-valid-base64!!!"

        with patch(
            "src.app.core.config.settings", mock_settings
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_value_error_from_credentials_returns_none(
        self, valid_gsc_credentials: str
    ) -> None:
        """Returns None when from_service_account_info raises ValueError."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                side_effect=ValueError("Invalid credentials"),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_type_error_from_credentials_returns_none(
        self, valid_gsc_credentials: str
    ) -> None:
        """Returns None when from_service_account_info raises TypeError."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                side_effect=TypeError("Wrong type"),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_generic_exception_returns_none(
        self, valid_gsc_credentials: str
    ) -> None:
        """Returns None when an unexpected exception occurs."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ),
            patch(
                "src.app.services.google_service.build",
                side_effect=Exception("Build failed"),
            ),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is None

    @pytest.mark.asyncio
    async def test_circuit_breaker_open_returns_none(
        self, valid_gsc_credentials: str, open_circuit_breaker: CircuitBreaker
    ) -> None:
        """Returns None when circuit breaker is open."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = valid_gsc_credentials
        worker_ctx: dict[str, Any] = {"gsc_circuit": open_circuit_breaker}

        with patch(
            "src.app.core.config.settings", mock_settings
        ):
            service = GoogleService(worker_ctx=worker_ctx)
            result = await service.get_search_console_service()

        assert result is None


class TestGetSearchConsoleServiceEnvFallback:
    """Tests for environment variable fallback."""

    @pytest.mark.asyncio
    async def test_uses_env_var_when_settings_none(
        self, valid_gsc_credentials: str
    ) -> None:
        """Falls back to environment variable when settings is None."""
        mock_settings = MagicMock()
        mock_settings.GSC_CREDENTIALS = None
        mock_credentials = MagicMock()
        mock_credentials.with_subject.return_value = mock_credentials
        mock_service = MagicMock()

        with (
            patch(
                "src.app.core.config.settings", mock_settings
            ),
            patch(
                "src.app.services.google_service.os.getenv",
                return_value=valid_gsc_credentials,
            ),
            patch(
                "src.app.services.google_service.service_account.Credentials.from_service_account_info",
                return_value=mock_credentials,
            ),
            patch(
                "src.app.services.google_service.build",
                return_value=mock_service,
            ),
        ):
            service = GoogleService(worker_ctx=None)
            result = await service.get_search_console_service()

        assert result is mock_service
