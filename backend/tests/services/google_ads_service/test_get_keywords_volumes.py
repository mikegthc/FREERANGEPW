"""Tests for GoogleAdsService.get_keywords_volumes() method.

Tests cover:
- Successful volume retrieval
- Empty keywords input
- Case-insensitive keyword deduplication
- Batching logic
- Partial success with errors
- Full failure handling
- Circuit breaker open exception
- GoogleAdsException handling
- Inter-batch delay
"""

from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.ads.googleads.errors import GoogleAdsException

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.google_ads_service import GoogleAdsKeywordResponse, GoogleAdsService

from .conftest import make_historical_metrics_response


class TestGetKeywordsVolumesSuccess:
    """Tests for successful get_keywords_volumes execution."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_success_returns_google_ads_keyword_response(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that successful call returns GoogleAdsKeywordResponse with data."""
        service = google_ads_service_with_mock_client

        mock_response = make_historical_metrics_response(
            keywords=[("test keyword", 1000), ("another keyword", 500)]
        )

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(return_value=mock_response),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["test keyword", "another keyword"],
            )

            assert isinstance(result, GoogleAdsKeywordResponse)
            assert result.error is None
            assert len(result.data) == 2

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_success_returns_correct_volumes(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that returned volumes match API response."""
        service = google_ads_service_with_mock_client

        mock_response = make_historical_metrics_response(
            keywords=[("seo tips", 2500), ("seo tools", 1500)]
        )

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(return_value=mock_response),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["seo tips", "seo tools"],
            )

            # Find the keyword data by keyword name
            seo_tips_data = next(
                item for item in result.data if item["keyword"] == "seo tips"
            )
            seo_tools_data = next(
                item for item in result.data if item["keyword"] == "seo tools"
            )

            assert seo_tips_data["volume"] == 2500
            assert seo_tools_data["volume"] == 1500

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_response_has_keyword_and_volume_keys(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that response data items have keyword and volume keys."""
        service = google_ads_service_with_mock_client

        mock_response = make_historical_metrics_response(keywords=[("test", 100)])

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(return_value=mock_response),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["test"],
            )

            assert "keyword" in result.data[0]
            assert "volume" in result.data[0]


class TestGetKeywordsVolumesEmptyInput:
    """Tests for empty input handling."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_empty_keywords_returns_empty_data(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that empty keywords list returns empty data list."""
        service = google_ads_service_with_mock_client

        result = await service.get_keywords_volumes(
            customer_id="1234567890",
            keywords=[],
        )

        assert result.data == []
        assert result.error is None

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_all_empty_strings_returns_empty_data(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that list of empty strings returns empty data."""
        service = google_ads_service_with_mock_client

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["", "  ", ""],
            )

            assert result.data == []
            assert result.error is None


class TestGetKeywordsVolumesDeduplication:
    """Tests for keyword deduplication."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_deduplicates_by_case_insensitive_normalization(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that keywords are deduplicated case-insensitively."""
        service = google_ads_service_with_mock_client

        captured_keywords: list[str] = []

        mock_response = make_historical_metrics_response(keywords=[("Test Keyword", 1000)])

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            request = args[1]
            captured_keywords.extend(list(request.keywords))
            return mock_response

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["Test Keyword", "test keyword", "TEST KEYWORD"],
            )

            # Only one unique keyword should be sent (first occurrence preserved)
            assert len(captured_keywords) == 1
            assert captured_keywords[0] == "Test Keyword"
            assert len(result.data) == 1

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_preserves_first_occurrence(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that first occurrence of keyword is preserved."""
        service = google_ads_service_with_mock_client

        captured_keywords: list[str] = []

        mock_response = make_historical_metrics_response(keywords=[("SEO Tips", 1000)])

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            request = args[1]
            captured_keywords.extend(list(request.keywords))
            return mock_response

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["SEO Tips", "seo tips"],  # First is "SEO Tips"
            )

            assert captured_keywords[0] == "SEO Tips"


class TestGetKeywordsVolumesBatching:
    """Tests for batching logic."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_batches_requests_when_exceeds_batch_size(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that requests are batched when keywords exceed batch_size."""
        service = google_ads_service_with_mock_client

        batch_call_count = 0

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal batch_call_count
            batch_call_count += 1
            return make_historical_metrics_response(keywords=[])

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            keywords = [f"keyword{i}" for i in range(150)]

            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
                batch_size=100,
                inter_batch_delay_s=0,  # Skip delay for test speed
            )

            # 150 keywords with batch_size=100 should result in 2 batches
            assert batch_call_count == 2

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_single_batch_when_under_batch_size(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that single batch is used when keywords under batch_size."""
        service = google_ads_service_with_mock_client

        batch_call_count = 0

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal batch_call_count
            batch_call_count += 1
            return make_historical_metrics_response(keywords=[])

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            keywords = [f"keyword{i}" for i in range(50)]

            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
                batch_size=100,
            )

            assert batch_call_count == 1

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_applies_inter_batch_delay(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that inter_batch_delay is applied between batches."""
        service = google_ads_service_with_mock_client

        sleep_calls: list[float] = []

        async def mock_sleep(delay: float) -> None:
            sleep_calls.append(delay)

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        keywords = [f"keyword{i}" for i in range(200)]

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(
                    return_value=make_historical_metrics_response(keywords=[])
                ),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
            patch("asyncio.sleep", new=mock_sleep),
        ):
            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
                batch_size=100,
                inter_batch_delay_s=0.5,
            )

        # With 200 keywords and batch_size=100: 2 full batches
        # Delay is applied after each full batch
        assert len(sleep_calls) == 2
        assert all(delay == 0.5 for delay in sleep_calls)


class TestGetKeywordsVolumesPartialSuccess:
    """Tests for partial success scenarios."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_partial_success_returns_partial_data_with_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that partial success returns data from successful batches."""
        service = google_ads_service_with_mock_client

        call_count = 0

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First batch fails
                raise Exception("Batch 1 failed")
            # Second batch succeeds
            return make_historical_metrics_response(keywords=[("keyword100", 500), ("keyword101", 600)])

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        keywords = [f"keyword{i}" for i in range(150)]

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
                batch_size=100,
                inter_batch_delay_s=0,
            )

            # Should have partial data and an error message
            assert result.error is not None
            assert "Partial success" in result.error
            # Data should contain all keywords but only some have volumes
            assert any(item["volume"] is not None for item in result.data)


class TestGetKeywordsVolumesFullFailure:
    """Tests for full failure scenarios."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_all_batches_fail_returns_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that when all batches fail, error is returned."""
        service = google_ads_service_with_mock_client

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        keywords = ["keyword1", "keyword2"]

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=Exception("API error")),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
            )

            assert result.error is not None
            assert "Failed to get any keyword data" in result.error
            # Data should still have the keyword structure but with None volumes
            assert len(result.data) == 2
            assert all(item["volume"] is None for item in result.data)


class TestGetKeywordsVolumesCircuitBreaker:
    """Tests for circuit breaker integration."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_circuit_open_returns_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
        open_circuit_breaker: CircuitBreaker,
    ) -> None:
        """Test that open circuit returns error in response."""
        service = google_ads_service_with_mock_client
        service.circuit_breaker = open_circuit_breaker

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        keywords = ["test keyword"]

        with (
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
            )

            assert result.error is not None
            assert "circuit" in result.error.lower()
            assert "open" in result.error.lower()


class TestGetKeywordsVolumesGoogleAdsException:
    """Tests for GoogleAdsException handling."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_google_ads_exception_returns_error(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that GoogleAdsException is handled and returns error."""
        service = google_ads_service_with_mock_client

        # Create a mock GoogleAdsException
        mock_error = MagicMock()
        mock_error.code.return_value.name = "INTERNAL_ERROR"

        mock_exception = MagicMock(spec=GoogleAdsException)
        mock_exception.error = mock_error

        ads_client = cast(MagicMock, service.client)
        mock_ga_service = MagicMock()
        mock_ga_service.language_constant_path.return_value = "languageConstants/1001"
        ads_client.get_service.return_value = mock_ga_service

        keywords = ["test keyword"]

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_exception),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
        ):
            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
            )

            assert result.error is not None
            assert "Google Ads" in result.error or "Failed to get" in result.error


class TestGetKeywordsVolumesDefaultParameters:
    """Tests for default parameter values."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_default_language_is_de(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that default language is 'de'."""
        service = google_ads_service_with_mock_client

        language_code_used = None

        async def mock_get_language(customer_id: str, code: str = "en") -> int:
            nonlocal language_code_used
            language_code_used = code
            return 1001

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(
                    return_value=make_historical_metrics_response(
                        keywords=[("test", 100)]
                    )
                ),
            ),
            patch.object(
                service, "get_language_constant_by_code", new=mock_get_language
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
            patch.object(
                service.client,
                "get_service",
                new=MagicMock(
                    return_value=MagicMock(
                        language_constant_path=MagicMock(
                            return_value="languageConstants/1001"
                        )
                    )
                ),
            ),
        ):

            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["test"],
                # Not specifying language - should use default "de"
            )

            assert language_code_used == "de"

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_default_country_code_is_de(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that default country_code is 'DE'."""
        service = google_ads_service_with_mock_client

        country_code_used = None

        async def mock_get_geo(country_code: str, customer_id: str) -> str:
            nonlocal country_code_used
            country_code_used = country_code
            return "geoTargetConstants/2276"

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(
                    return_value=make_historical_metrics_response(
                        keywords=[("test", 100)]
                    )
                ),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service, "get_geo_target_constant_by_country_code", new=mock_get_geo
            ),
            patch.object(
                service.client,
                "get_service",
                new=MagicMock(
                    return_value=MagicMock(
                        language_constant_path=MagicMock(
                            return_value="languageConstants/1001"
                        )
                    )
                ),
            ),
        ):

            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["test"],
                # Not specifying country_code - should use default "DE"
            )

            assert country_code_used == "DE"

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_default_batch_size_is_100(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that default batch_size is 100."""
        service = google_ads_service_with_mock_client

        batch_sizes: list[int] = []

        async def mock_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            request = args[1]
            batch_sizes.append(len(list(request.keywords)))
            return make_historical_metrics_response(keywords=[])

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(side_effect=mock_execute),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
            patch.object(
                service.client,
                "get_service",
                new=MagicMock(
                    return_value=MagicMock(
                        language_constant_path=MagicMock(
                            return_value="languageConstants/1001"
                        )
                    )
                ),
            ),
        ):

            # Create 150 keywords - should result in 2 batches with default batch_size=100
            keywords = [f"keyword{i}" for i in range(150)]

            await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=keywords,
                inter_batch_delay_s=0,
                # Not specifying batch_size - should use default 100
            )
            assert batch_sizes == [100, 50]


class TestGetKeywordsVolumesNoneVolumes:
    """Tests for handling None volumes from API."""

    @pytest.mark.asyncio
    async def test_get_keywords_volumes_none_volume_from_api_preserved(
        self,
        google_ads_service_with_mock_client: GoogleAdsService,
    ) -> None:
        """Test that None volumes from API are preserved in response."""
        service = google_ads_service_with_mock_client

        mock_response = make_historical_metrics_response(
            keywords=[("known keyword", 500), ("unknown keyword", None)]
        )

        with (
            patch.object(
                service.circuit_breaker,
                "execute",
                new=AsyncMock(return_value=mock_response),
            ),
            patch.object(
                service,
                "get_language_constant_by_code",
                new=AsyncMock(return_value=1001),
            ),
            patch.object(
                service,
                "get_geo_target_constant_by_country_code",
                new=AsyncMock(return_value="geoTargetConstants/2276"),
            ),
            patch.object(
                service.client,
                "get_service",
                new=MagicMock(
                    return_value=MagicMock(
                        language_constant_path=MagicMock(
                            return_value="languageConstants/1001"
                        )
                    )
                ),
            ),
        ):

            result = await service.get_keywords_volumes(
                customer_id="1234567890",
                keywords=["known keyword", "unknown keyword"],
            )

            known_data = next(
                item for item in result.data if item["keyword"] == "known keyword"
            )
            unknown_data = next(
                item for item in result.data if item["keyword"] == "unknown keyword"
            )

            assert known_data["volume"] == 500
            assert unknown_data["volume"] is None
