"""Tests for AIService.client property."""

from unittest.mock import MagicMock, patch

import pytest

from src.app.services.ai_service import AIService


class TestAIServiceClientProperty:
    """Tests for AIService.client property lazy initialization."""

    def test_client_lazy_initialization_creates_openai_client(self) -> None:
        """Test that client property creates AsyncOpenAI on first access."""
        service = AIService(api_key="test-api-key", mock=False)

        with patch("src.app.services.ai_service.AsyncOpenAI") as mock_openai:
            mock_client = MagicMock()
            mock_openai.return_value = mock_client

            with patch("src.app.services.ai_service.settings") as mock_settings:
                mock_settings.OPENAI_API_TYPE = "openai"

                result = service.client

                mock_openai.assert_called_once_with(api_key="test-api-key", timeout=60.0)
                assert result is mock_client

    def test_client_creates_azure_client_when_api_type_azure(self) -> None:
        """Test that client property creates AsyncAzureOpenAI when API type is azure."""
        service = AIService(api_key="test-api-key", mock=False)

        with patch("src.app.services.ai_service.AsyncAzureOpenAI") as mock_azure:
            mock_client = MagicMock()
            mock_azure.return_value = mock_client

            with patch("src.app.services.ai_service.settings") as mock_settings:
                mock_settings.OPENAI_API_TYPE = "azure"
                mock_settings.AZURE_OPENAI_API_KEY = "azure-key"
                mock_settings.AZURE_OPENAI_ENDPOINT = "https://test.openai.azure.com"
                mock_settings.AZURE_OPENAI_API_VERSION = "2024-02-01"

                result = service.client

                mock_azure.assert_called_once_with(
                    api_key="azure-key",
                    azure_endpoint="https://test.openai.azure.com",
                    api_version="2024-02-01",
                    timeout=60.0,
                )
                assert result is mock_client

    def test_client_returns_cached_client_on_subsequent_access(self) -> None:
        """Test that client property returns cached instance on subsequent access."""
        service = AIService(api_key="test-api-key", mock=False)
        mock_client = MagicMock()
        service._client = mock_client

        result1 = service.client
        result2 = service.client

        assert result1 is mock_client
        assert result2 is mock_client
        assert result1 is result2

    def test_client_mock_mode_raises_assertion_error(self) -> None:
        """Test that accessing client in mock mode raises AssertionError."""
        service = AIService(api_key="test-api-key", mock=True)

        with pytest.raises(AssertionError):
            _ = service.client

    def test_client_uses_provided_api_key(self) -> None:
        """Test that the provided API key is passed to the client."""
        custom_key = "custom-api-key-12345"
        service = AIService(api_key=custom_key, mock=False)

        with patch("src.app.services.ai_service.AsyncOpenAI") as mock_openai:
            mock_client = MagicMock()
            mock_openai.return_value = mock_client

            with patch("src.app.services.ai_service.settings") as mock_settings:
                mock_settings.OPENAI_API_TYPE = "openai"

                _ = service.client

                call_kwargs = mock_openai.call_args[1]
                assert call_kwargs["api_key"] == custom_key
