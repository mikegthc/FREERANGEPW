"""Tests for GoogleAdsService.get_language_constant_by_code() method.

Tests cover:
- Successful language constant retrieval
- ValueError when language code not found
"""

from typing import cast
from unittest.mock import MagicMock

import pytest

from src.app.services.google_ads_service import GoogleAdsService

from .conftest import make_language_constant_row


class TestGetLanguageConstantSuccess:
    """Tests for successful language constant retrieval."""

    @pytest.mark.asyncio
    async def test_get_language_constant_valid_code_returns_language_id(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that valid language code returns correct language_id."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [make_language_constant_row(language_id=1001, code="de")]
        ads_client.get_service.return_value = mock_ga_service

        result = await service.get_language_constant_by_code(
            customer_id="1234567890",
            code="de",
        )

        assert result == 1001

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("language_code", "expected_language_id"),
        [
            ("de", 1001),
            ("en", 1000),
            ("fr", 1002),
            ("es", 1003),
        ],
        ids=["german", "english", "french", "spanish"],
    )
    async def test_get_language_constant_various_codes_returns_correct_id(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
        language_code: str,
        expected_language_id: int,
    ) -> None:
        """Test that various language codes return correct IDs."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [
            make_language_constant_row(
                language_id=expected_language_id,
                code=language_code,
            )
        ]
        ads_client.get_service.return_value = mock_ga_service

        result = await service.get_language_constant_by_code(
            customer_id="1234567890",
            code=language_code,
        )

        assert result == expected_language_id

    @pytest.mark.asyncio
    async def test_get_language_constant_default_code_is_en(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that default language code is 'en'."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [make_language_constant_row(language_id=1000, code="en")]
        ads_client.get_service.return_value = mock_ga_service

        await service.get_language_constant_by_code(
            customer_id="1234567890",
            # No code parameter - should use default "en"
        )

        call_kwargs = mock_ga_service.search.call_args[1]
        assert "'en'" in call_kwargs["query"]

    @pytest.mark.asyncio
    async def test_get_language_constant_sends_correct_query(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that correct GAQL query is sent."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [make_language_constant_row(language_id=1001, code="de")]
        ads_client.get_service.return_value = mock_ga_service

        await service.get_language_constant_by_code(
            customer_id="1234567890",
            code="de",
        )

        mock_ga_service.search.assert_called_once()
        call_kwargs = mock_ga_service.search.call_args[1]
        assert call_kwargs["customer_id"] == "1234567890"
        assert "de" in call_kwargs["query"]
        assert "language_constant" in call_kwargs["query"].lower()


class TestGetLanguageConstantErrors:
    """Tests for error handling."""

    @pytest.mark.asyncio
    async def test_get_language_constant_invalid_code_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that invalid language code raises ValueError."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = []  # Empty result
        ads_client.get_service.return_value = mock_ga_service

        with pytest.raises(ValueError, match="No language found for code: xx"):
            await service.get_language_constant_by_code(
                customer_id="1234567890",
                code="xx",
            )

    @pytest.mark.asyncio
    async def test_get_language_constant_empty_response_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that empty API response raises ValueError."""
        service = google_ads_service_with_mock_client

        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = iter([])  # Empty iterator
        ads_client.get_service.return_value = mock_ga_service

        with pytest.raises(ValueError, match="No language found"):
            await service.get_language_constant_by_code(
                customer_id="1234567890",
                code="zz",
            )
