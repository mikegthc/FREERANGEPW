"""Tests for SerpAPI request models."""

import pytest
from pydantic import ValidationError

from src.app.services.serp_service import SerpApiKeywordRequest, SerpApiRequest


class TestSerpApiRequest:
    """Tests for SerpApiRequest model."""

    @pytest.mark.parametrize(
        ("input_gl", "expected_gl"),
        [
            ("de", "DE"),
            ("De", "DE"),
            ("DE", "DE"),
            ("us", "US"),
        ],
    )
    def test_country_code_uppercased(self, input_gl: str, expected_gl: str) -> None:
        """Test that gl field is uppercased."""
        request = SerpApiRequest(
            query="test",
            gl=input_gl,
            hl="de",
            location="Germany",
            google_domain="google.de",
        )

        assert request.gl == expected_gl

    @pytest.mark.parametrize(
        ("input_hl", "expected_hl"),
        [
            ("DE", "de"),
            ("De", "de"),
            ("de", "de"),
            ("EN", "en"),
            ("en-US", "en-us"),
        ],
    )
    def test_language_code_lowercased(self, input_hl: str, expected_hl: str) -> None:
        """Test that hl field is lowercased."""
        request = SerpApiRequest(
            query="test",
            gl="DE",
            hl=input_hl,
            location="Germany",
            google_domain="google.de",
        )

        assert request.hl == expected_hl

    @pytest.mark.parametrize(
        ("country_code", "expected_domain"),
        [
            ("US", "google.com"),
            ("AU", "google.com.au"),
            ("BR", "google.com.br"),
            ("UK", "google.co.uk"),
            ("IN", "google.co.in"),
            ("JP", "google.co.jp"),
            ("KR", "google.co.kr"),
            ("NZ", "google.co.nz"),
            ("DE", "google.de"),
            ("FR", "google.fr"),
            ("ES", "google.es"),
        ],
    )
    def test_get_google_domain_returns_correct_domains(
        self, country_code: str, expected_domain: str
    ) -> None:
        """Test that get_google_domain returns correct domain for country code."""
        result = SerpApiRequest.get_google_domain(country_code)

        assert result == expected_domain

    @pytest.mark.parametrize(
        ("country_code", "expected_location"),
        [
            ("DE", "Germany"),
            ("CZ", "Czechia"),
            ("AU", "Australia"),
            ("CH", "Switzerland"),
            ("FR", "France"),
            ("US", "United States"),
            ("UK", "United Kingdom"),
            ("ES", "Spain"),
            ("IT", "Italy"),
            ("NL", "Netherlands"),
            ("PL", "Poland"),
            ("AT", "Austria"),
            ("IE", "Ireland"),
            ("XX", "Germany"),  # Unknown defaults to Germany
        ],
    )
    def test_get_location_returns_correct_locations(
        self, country_code: str, expected_location: str
    ) -> None:
        """Test that get_location returns correct location string for country code."""
        result = SerpApiRequest.get_location(country_code)

        assert result == expected_location

    def test_to_params_returns_expected_dict(self) -> None:
        """Test that to_params returns correct parameter dict."""
        request = SerpApiRequest(
            query="seo tips",
            gl="DE",
            hl="de",
            location="Germany",
            google_domain="google.de",
            offset=10,
            num_results=5,
        )

        params = request.to_params()

        assert params["q"] == "seo tips"
        assert params["gl"] == "DE"
        assert params["hl"] == "de"
        assert params["location"] == "Germany"
        assert params["google_domain"] == "google.de"
        assert params["start"] == 10
        assert params["num"] == 5
        assert params["engine"] == "google_light"
        assert params["no_cache"] == "true"
        assert "api_key" in params

    def test_default_values_applied(self) -> None:
        """Test that default values are applied correctly."""
        request = SerpApiRequest(
            query="test",
            gl="DE",
            hl="de",
            location="Germany",
            google_domain="google.de",
        )

        assert request.offset == 0
        assert request.num_results == 10

    def test_query_min_length_validation(self) -> None:
        """Test that query requires minimum length."""
        with pytest.raises(ValidationError, match="String should have at least 1 character"):
            SerpApiRequest(
                query="",
                gl="DE",
                hl="de",
                location="Germany",
                google_domain="google.de",
            )

    def test_invalid_google_domain_validation(self) -> None:
        """Test that invalid google_domain raises validation error."""
        with pytest.raises(ValidationError, match="String should match pattern"):
            SerpApiRequest(
                query="test",
                gl="DE",
                hl="de",
                location="Germany",
                google_domain="invalid-domain.com",
            )

    @pytest.mark.parametrize(
        "valid_domain",
        [
            "google.com",
            "google.de",
            "google.co.uk",
            "google.com.au",
            "google.com.br",
        ],
    )
    def test_valid_google_domains_accepted(self, valid_domain: str) -> None:
        """Test that valid google domains are accepted."""
        request = SerpApiRequest(
            query="test",
            gl="DE",
            hl="de",
            location="Germany",
            google_domain=valid_domain,
        )

        assert request.google_domain == valid_domain

    def test_num_results_max_validation(self) -> None:
        """Test that num_results cannot exceed 10."""
        with pytest.raises(ValidationError, match="less than or equal to 10"):
            SerpApiRequest(
                query="test",
                gl="DE",
                hl="de",
                location="Germany",
                google_domain="google.de",
                num_results=11,
            )


class TestSerpApiKeywordRequest:
    """Tests for SerpApiKeywordRequest model."""

    def test_to_params_returns_expected_dict(self) -> None:
        """Test that to_params returns correct parameter dict."""
        request = SerpApiKeywordRequest(
            query="seo tools",
            gl="US",
            hl="en",
            google_domain="google.com",
        )

        params = request.to_params()

        assert params["q"] == "seo tools"
        assert params["gl"] == "US"
        assert params["hl"] == "en"
        assert params["google_domain"] == "google.com"
        assert params["engine"] == "google_autocomplete"
        assert "api_key" in params

    def test_get_google_domain_delegates_to_serp_api_request(self) -> None:
        """Test that get_google_domain delegates to SerpApiRequest."""
        result = SerpApiKeywordRequest.get_google_domain("DE")

        assert result == "google.de"
        assert result == SerpApiRequest.get_google_domain("DE")

    @pytest.mark.parametrize(
        ("input_gl", "expected_gl"),
        [
            ("de", "DE"),
            ("us", "US"),
        ],
    )
    def test_country_code_uppercased(self, input_gl: str, expected_gl: str) -> None:
        """Test that gl field is uppercased."""
        request = SerpApiKeywordRequest(
            query="test",
            gl=input_gl,
            hl="de",
            google_domain="google.de",
        )

        assert request.gl == expected_gl

    @pytest.mark.parametrize(
        ("input_hl", "expected_hl"),
        [
            ("DE", "de"),
            ("EN", "en"),
        ],
    )
    def test_language_code_lowercased(self, input_hl: str, expected_hl: str) -> None:
        """Test that hl field is lowercased."""
        request = SerpApiKeywordRequest(
            query="test",
            gl="DE",
            hl=input_hl,
            google_domain="google.de",
        )

        assert request.hl == expected_hl
