"""Tests for Semrush request models."""


from src.app.services.semrush_service import SemrushKeywordDataRequest, SemrushKeywordRequest


class TestSemrushKeywordRequest:
    """Tests for SemrushKeywordRequest model."""

    def test_to_params_returns_expected_dict(self) -> None:
        """Test that to_params returns correct parameter dict."""
        request = SemrushKeywordRequest(
            keyword="seo tips",
            database="de",
            keyword_count=20,
        )

        params = request.to_params()

        assert params["phrase"] == "seo tips"
        assert params["database"] == "de"
        assert params["display_limit"] == 20
        assert params["type"] == "phrase_related"
        assert params["export_columns"] == "Ph,Nq,Kd,In"
        assert "key" in params

    def test_default_keyword_count_applied(self) -> None:
        """Test that default keyword_count is applied from settings."""
        request = SemrushKeywordRequest(
            keyword="test",
            database="us",
        )

        # Default should come from settings.SEMRUSH_RELATED_KEYWORD_COUNT
        params = request.to_params()
        assert "display_limit" in params


class TestSemrushKeywordDataRequest:
    """Tests for SemrushKeywordDataRequest model."""

    def test_to_params_returns_expected_dict(self) -> None:
        """Test that to_params returns correct parameter dict."""
        request = SemrushKeywordDataRequest(
            keywords=["seo", "marketing", "content"],
            database="de",
        )

        params = request.to_params()

        assert params["phrase"] == "seo;marketing;content"
        assert params["database"] == "de"
        assert params["type"] == "phrase_these"
        assert params["export_columns"] == "Ph,Nq,Kd,In"
        assert "key" in params

    def test_to_params_joins_keywords_with_semicolon(self) -> None:
        """Test that keywords are joined with semicolons."""
        request = SemrushKeywordDataRequest(
            keywords=["keyword one", "keyword two"],
            database="us",
        )

        params = request.to_params()

        assert params["phrase"] == "keyword one;keyword two"

    def test_to_params_single_keyword(self) -> None:
        """Test that single keyword works correctly."""
        request = SemrushKeywordDataRequest(
            keywords=["single"],
            database="de",
        )

        params = request.to_params()

        assert params["phrase"] == "single"

    def test_empty_keywords_list(self) -> None:
        """Test that empty keywords list produces empty phrase."""
        request = SemrushKeywordDataRequest(
            keywords=[],
            database="de",
        )

        params = request.to_params()

        assert params["phrase"] == ""
