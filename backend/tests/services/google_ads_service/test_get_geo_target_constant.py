"""Tests for GoogleAdsService.get_geo_target_constant_by_country_code() method.

Tests cover:
- Successful geo target constant retrieval
- ValueError when country code not found
"""

from typing import cast
from unittest.mock import MagicMock

import pytest

from src.app.services.google_ads_service import GoogleAdsService

from .conftest import make_geo_target_constant_row


class TestGetGeoTargetConstantSuccess:
    """Tests for successful geo target constant retrieval."""

    @pytest.mark.asyncio
    async def test_get_geo_target_constant_valid_code_returns_resource_name(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that valid country code returns correct resource_name."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [
            make_geo_target_constant_row(
                resource_name="geoTargetConstants/2276",
                country_code="DE",
            )
        ]
        ads_client.get_service.return_value = mock_ga_service

        result = await service.get_geo_target_constant_by_country_code(
            country_code="DE",
            customer_id="1234567890",
        )

        assert result == "geoTargetConstants/2276"

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("country_code", "expected_resource_name"),
        [
            ("DE", "geoTargetConstants/2276"),
            ("US", "geoTargetConstants/2840"),
            ("GB", "geoTargetConstants/2826"),
            ("FR", "geoTargetConstants/2250"),
        ],
        ids=["germany", "usa", "uk", "france"],
    )
    async def test_get_geo_target_constant_various_countries_returns_correct_resource(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
        country_code: str,
        expected_resource_name: str,
    ) -> None:
        """Test that various country codes return correct resource names."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [
            make_geo_target_constant_row(
                resource_name=expected_resource_name,
                country_code=country_code,
            )
        ]
        ads_client.get_service.return_value = mock_ga_service

        result = await service.get_geo_target_constant_by_country_code(
            country_code=country_code,
            customer_id="1234567890",
        )

        assert result == expected_resource_name

    @pytest.mark.asyncio
    async def test_get_geo_target_constant_sends_correct_query(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that correct GAQL query is sent."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = [make_geo_target_constant_row(country_code="DE")]
        ads_client.get_service.return_value = mock_ga_service

        await service.get_geo_target_constant_by_country_code(
            country_code="DE",
            customer_id="1234567890",
        )

        mock_ga_service.search.assert_called_once()
        call_kwargs = mock_ga_service.search.call_args[1]
        assert call_kwargs["customer_id"] == "1234567890"
        assert "DE" in call_kwargs["query"]
        assert "Country" in call_kwargs["query"]
        assert "ENABLED" in call_kwargs["query"]


class TestGetGeoTargetConstantErrors:
    """Tests for error handling."""

    @pytest.mark.asyncio
    async def test_get_geo_target_constant_invalid_code_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that invalid country code raises ValueError."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = []  # Empty result
        ads_client.get_service.return_value = mock_ga_service

        with pytest.raises(ValueError, match="No geo target constant found for country code XX"):
            await service.get_geo_target_constant_by_country_code(
                country_code="XX",
                customer_id="1234567890",
            )

    @pytest.mark.asyncio
    async def test_get_geo_target_constant_empty_response_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that empty API response raises ValueError."""
        service = google_ads_service_with_mock_client
        ads_client = cast(MagicMock, service.client)

        mock_ga_service = MagicMock()
        mock_ga_service.search.return_value = iter([])  # Empty iterator
        ads_client.get_service.return_value = mock_ga_service

        with pytest.raises(ValueError, match="No geo target constant found"):
            await service.get_geo_target_constant_by_country_code(
                country_code="ZZ",
                customer_id="1234567890",
            )
