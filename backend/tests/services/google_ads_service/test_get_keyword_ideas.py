"""Tests for GoogleAdsService.get_keyword_ideas() method.

Tests cover:
- Successful keyword ideas generation
- ValueError when neither keyword_texts nor page_url provided
- URL seed usage when only page_url provided
- Keyword seed usage when only keyword_texts provided
- Keyword and URL seed usage when both provided
- Circuit breaker wrapping of execution
"""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.google_ads_service import GoogleAdsService

from .conftest import make_keyword_ideas_pager


class TestGetKeywordIdeasSuccess:
    """Tests for successful get_keyword_ideas execution."""

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_success_calls_circuit_breaker_execute(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that get_keyword_ideas calls circuit breaker execute."""
        service = google_ads_service_with_mock_client

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            language="de",
            keyword_texts=["insurance"],
            country_code="DE",
        )

        service.circuit_breaker.execute.assert_called_once()


class TestGetKeywordIdeasValidation:
    """Tests for get_keyword_ideas input validation."""

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_neither_keywords_nor_url_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that ValueError is raised when neither keyword_texts nor page_url provided."""
        service = google_ads_service_with_mock_client

        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        with pytest.raises(
            ValueError,
            match="At least one of keywords or page URL is required, but neither was specified.",
        ):
            await service.get_keyword_ideas(
                customer_id="1234567890",
                keyword_texts=None,
                page_url=None,
            )

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_empty_keywords_and_no_url_raises_value_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that empty keyword list with no URL raises ValueError."""
        service = google_ads_service_with_mock_client

        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        with pytest.raises(
            ValueError,
            match="At least one of keywords or page URL is required",
        ):
            await service.get_keyword_ideas(
                customer_id="1234567890",
                keyword_texts=[],
                page_url=None,
            )


class TestGetKeywordIdeasSeedConfiguration:
    """Tests for seed configuration based on input parameters."""

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_only_page_url_sets_url_seed(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that only page_url sets url_seed."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            keyword_texts=None,
            page_url="https://example.com/insurance",
        )

        assert captured_request.url_seed.url == "https://example.com/insurance"

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_only_keywords_calls_keyword_seed_extend(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that only keyword_texts calls keyword_seed.keywords.extend."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            keyword_texts=["insurance", "car insurance"],
            page_url=None,
        )

        captured_request.keyword_seed.keywords.extend.assert_called_once_with(["insurance", "car insurance"])

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_both_keywords_and_url_sets_keyword_and_url_seed(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that both keyword_texts and page_url sets keyword_and_url_seed."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            keyword_texts=["insurance"],
            page_url="https://example.com/insurance",
        )

        assert captured_request.keyword_and_url_seed.url == "https://example.com/insurance"
        assert captured_request.keyword_and_url_seed.keywords == ["insurance"]


class TestGetKeywordIdeasCircuitBreaker:
    """Tests for circuit breaker integration."""

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_circuit_breaker_wraps_execution(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that circuit breaker execute is called."""
        service = google_ads_service_with_mock_client

        service.circuit_breaker.execute = AsyncMock(return_value=make_keyword_ideas_pager())
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            keyword_texts=["insurance"],
        )

        service.circuit_breaker.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_circuit_open_raises_exception(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
        open_circuit_breaker: CircuitBreaker,
    ) -> None:
        """Test that open circuit raises exception."""
        service = google_ads_service_with_mock_client
        service.circuit_breaker = open_circuit_breaker

        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        with pytest.raises(Exception, match="Circuit .* is OPEN"):
            await service.get_keyword_ideas(
                customer_id="1234567890",
                keyword_texts=["insurance"],
            )


class TestGetKeywordIdeasRequestConfiguration:
    """Tests for request configuration."""

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_sets_customer_id_in_request(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that customer_id is set in request."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="9876543210",
            keyword_texts=["test"],
        )

        assert captured_request.customer_id == "9876543210"

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_sets_language_in_request(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that language resource name is set in request."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            language="de",
            keyword_texts=["test"],
        )

        assert captured_request.language == "languageConstants/1001"

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_appends_geo_target_to_request(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that geo target constant is appended to request."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            country_code="DE",
            keyword_texts=["test"],
        )

        assert "geoTargetConstants/2276" in captured_request.geo_target_constants

    @pytest.mark.asyncio
    async def test_get_keyword_ideas_sets_include_adult_keywords_false(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that include_adult_keywords is set to False."""
        service = google_ads_service_with_mock_client

        captured_request = None

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal captured_request
            captured_request = args[1]
            return make_keyword_ideas_pager()

        service.circuit_breaker.execute = AsyncMock(side_effect=mock_execute)
        service.get_language_constant_by_code = AsyncMock(return_value=1001)
        service.get_geo_target_constant_by_country_code = AsyncMock(return_value="geoTargetConstants/2276")

        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        service.client.get_service.return_value = mock_ga_service

        await service.get_keyword_ideas(
            customer_id="1234567890",
            keyword_texts=["test"],
        )

        assert captured_request.include_adult_keywords is False
