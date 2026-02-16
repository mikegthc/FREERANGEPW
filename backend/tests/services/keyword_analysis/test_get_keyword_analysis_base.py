"""Tests for get_keyword_analysis_base function."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.brief import crud_brief_competitors
from src.app.models.seo import Brief, KeywordAnalysis
from src.app.services.keyword_analysis import (
    KeywordAnalysisBase,
    get_keyword_analysis_base,
)


@pytest.fixture
def mock_get_snapshot_analysis() -> Generator[AsyncMock]:
    """Mock get_snapshot_analysis to control domestic rank."""
    with patch(
        "src.app.services.keyword_analysis.get_snapshot_analysis",
        new_callable=AsyncMock,
    ) as mock:
        mock.return_value = {"number": 5}
        yield mock


@pytest.fixture
def mock_get_primary_competitors() -> Generator[AsyncMock]:
    """Mock crud_brief_competitors.get_primary_competitors."""
    with patch.object(
        crud_brief_competitors,
        "get_primary_competitors",
        new_callable=AsyncMock,
    ) as mock:
        mock.return_value = []
        yield mock


class TestGetKeywordAnalysisBaseMetadataValidation:
    """Tests for metadata validation."""

    @pytest.mark.asyncio
    async def test_none_metadata_raises_http_exception_404(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
    ) -> None:
        """Test that None analysis_metadata raises HTTPException 404."""
        test_brief_with_analysis_metadata.analysis_metadata = None

        with pytest.raises(HTTPException) as exc_info:
            await get_keyword_analysis_base(test_brief_with_analysis_metadata, db_session)

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Metadata not found"

    @pytest.mark.asyncio
    async def test_empty_metadata_raises_http_exception_404(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
    ) -> None:
        """Test that empty dict metadata raises HTTPException 404 (falsy check)."""
        test_brief_with_analysis_metadata.analysis_metadata = {}

        with pytest.raises(HTTPException) as exc_info:
            await get_keyword_analysis_base(test_brief_with_analysis_metadata, db_session)

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Metadata not found"


class TestGetKeywordAnalysisBaseSectionText:
    """Tests for section text retrieval."""

    @pytest.mark.asyncio
    async def test_with_section_returns_section_content(
        self,
        db_session: AsyncSession,
        test_brief_with_keyword_analysis_section: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that existing keyword_analysis section content is returned."""
        result = await get_keyword_analysis_base(
            test_brief_with_keyword_analysis_section, db_session
        )

        assert result.section_text == "Custom keyword analysis section text"
        assert result.display is True

    @pytest.mark.asyncio
    async def test_without_section_returns_default_text(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that missing section uses default text with focus_keyword."""
        result = await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        assert result.section_text == "Keyword analysis for 'test keyword'"
        assert result.display is True

    @pytest.mark.asyncio
    async def test_section_display_false_returns_false(
        self,
        db_session: AsyncSession,
        test_brief_with_section_display_false: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that section display=False is returned."""
        result = await get_keyword_analysis_base(
            test_brief_with_section_display_false, db_session
        )

        assert result.section_text == "Hidden section content"
        assert result.display is False


class TestGetKeywordAnalysisBaseDomesticRanking:
    """Tests for domestic ranking retrieval."""

    @pytest.mark.asyncio
    async def test_hasurl_calls_get_snapshot_analysis_with_correct_args(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that Brief (HasUrl) calls get_snapshot_analysis with correct args."""
        await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        mock_get_snapshot_analysis.assert_called_once_with(
            test_brief_with_analysis_metadata.id, db_session
        )

    @pytest.mark.asyncio
    async def test_non_hasurl_does_not_call_get_snapshot_analysis(
        self,
        db_session: AsyncSession,
        test_keyword_analysis_with_metadata: KeywordAnalysis,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that KeywordAnalysis (non-HasUrl) does not call get_snapshot_analysis."""
        with patch(
            "src.app.services.keyword_analysis.get_snapshot_analysis",
            new_callable=AsyncMock,
        ) as mock:
            await get_keyword_analysis_base(
                test_keyword_analysis_with_metadata, db_session
            )

            mock.assert_not_called()


class TestGetKeywordAnalysisBaseTrackedPages:
    """Tests for tracked page logic."""

    @pytest.mark.asyncio
    async def test_no_tracked_pages_returns_has_tracked_pages_false(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that no tracked pages returns has_tracked_pages=False."""
        result = await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        assert result.has_tracked_pages is False
        assert result.keyword_placement_suggestions == []

    @pytest.mark.asyncio
    async def test_with_tracked_pages_returns_has_tracked_pages_true(
        self,
        db_session: AsyncSession,
        test_brief_with_tracked_page: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that having tracked pages sets has_tracked_pages=True."""
        result = await get_keyword_analysis_base(
            test_brief_with_tracked_page, db_session
        )

        assert result.has_tracked_pages is True

    @pytest.mark.asyncio
    async def test_with_snapshot_and_placements_returns_grouped_suggestions(
        self,
        db_session: AsyncSession,
        test_brief_with_tracked_page_and_snapshot: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that placements are grouped by heading with correct structure."""
        result = await get_keyword_analysis_base(
            test_brief_with_tracked_page_and_snapshot, db_session
        )

        assert result.has_tracked_pages is True
        assert len(result.keyword_placement_suggestions) == 2

        # Verify first suggestion structure (h1 heading)
        h1_suggestion = next(
            s for s in result.keyword_placement_suggestions if s["type"] == "h1"
        )
        assert h1_suggestion["text"] == "Main Heading"
        assert len(h1_suggestion["suggestions"]) == 1
        assert h1_suggestion["suggestions"][0]["suggestion"] == "primary keyword"
        assert h1_suggestion["suggestions"][0]["number"] == 1000
        assert h1_suggestion["suggestions"][0]["manual"] is False

        # Verify second suggestion structure (h2 heading)
        h2_suggestion = next(
            s for s in result.keyword_placement_suggestions if s["type"] == "h2"
        )
        assert h2_suggestion["text"] == "Subheading"
        assert len(h2_suggestion["suggestions"]) == 1
        assert h2_suggestion["suggestions"][0]["suggestion"] == "secondary keyword"
        assert h2_suggestion["suggestions"][0]["number"] == 500
        assert h2_suggestion["suggestions"][0]["manual"] is True


class TestGetKeywordAnalysisBaseCompetitors:
    """Tests for competitor retrieval."""

    @pytest.mark.asyncio
    async def test_no_competitors_returns_empty_list(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that no competitors returns empty list."""
        result = await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        assert result.competitors == []

    @pytest.mark.asyncio
    async def test_competitors_dict_has_correct_keys_and_values(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_competitors: Brief,
        mock_get_snapshot_analysis: AsyncMock,
    ) -> None:
        """Test that competitor dict has correct keys and values."""
        mock_get_snapshot_analysis.return_value = {"number": 5}

        result = await get_keyword_analysis_base(
            test_brief_with_primary_competitors, db_session
        )

        # With domestic_rank=5, max = min(5, max(1, 4)) = 4 competitors
        assert len(result.competitors) == 4

        # Verify first competitor
        assert result.competitors[0] == {
            "position": 1,
            "name": "competitor1.example.com",
            "url": "https://competitor1.example.com/page",
            "domestic": False,
        }


class TestGetKeywordAnalysisBaseCompetitorTruncation:
    """Tests for competitor truncation logic."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "domestic_rank,expected_count",
        [
            (1, 1),   # min(5, max(1, 0)) = 1
            (2, 1),   # min(5, max(1, 1)) = 1
            (3, 2),   # min(5, max(1, 2)) = 2
            (5, 4),   # min(5, max(1, 4)) = 4
            (10, 5),  # min(5, max(1, 9)) = 5
        ],
    )
    async def test_hasurl_competitor_truncation_by_rank(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_competitors: Brief,
        domestic_rank: int,
        expected_count: int,
    ) -> None:
        """Test competitor truncation based on domestic rank."""
        with patch(
            "src.app.services.keyword_analysis.get_snapshot_analysis",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = {"number": domestic_rank}

            result = await get_keyword_analysis_base(
                test_brief_with_primary_competitors, db_session
            )

            assert len(result.competitors) == expected_count

    @pytest.mark.asyncio
    async def test_hasurl_none_domestic_rank_returns_1_competitor(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_competitors: Brief,
    ) -> None:
        """Test that None domestic rank returns 1 competitor."""
        with patch(
            "src.app.services.keyword_analysis.get_snapshot_analysis",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = {"number": None}
            # Keep non-empty metadata but without tracked_page_rank fallback
            test_brief_with_primary_competitors.analysis_metadata = {"some_key": "value"}

            result = await get_keyword_analysis_base(
                test_brief_with_primary_competitors, db_session
            )

            assert len(result.competitors) == 1

    @pytest.mark.asyncio
    async def test_non_hasurl_returns_max_10_competitors(
        self,
        db_session: AsyncSession,
        test_keyword_analysis_with_metadata: KeywordAnalysis,
    ) -> None:
        """Test that non-HasUrl objects return max 10 competitors."""
        mock_competitors = []
        for i in range(15):
            mock_competitor = AsyncMock()
            mock_competitor.competitor_page.page_metadata = {"position": i + 1}
            mock_competitor.competitor_page.domain = f"competitor{i}.com"
            mock_competitor.competitor_page.url = f"https://competitor{i}.com/page"
            mock_competitors.append(mock_competitor)

        with patch.object(
            crud_brief_competitors,
            "get_primary_competitors",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = mock_competitors

            result = await get_keyword_analysis_base(
                test_keyword_analysis_with_metadata, db_session
            )

            assert len(result.competitors) == 10


class TestGetKeywordAnalysisBaseDomesticInsertion:
    """Tests for domestic competitor insertion logic."""

    @pytest.mark.asyncio
    async def test_domestic_match_by_domain_marks_domestic_true(
        self,
        db_session: AsyncSession,
        test_brief_with_tracked_page: Brief,
        mock_get_snapshot_analysis: AsyncMock,
    ) -> None:
        """Test that matching domestic domain marks competitor as domestic."""
        mock_get_snapshot_analysis.return_value = {"number": 5}

        mock_competitor = AsyncMock()
        mock_competitor.competitor_page.page_metadata = {"position": 1}
        mock_competitor.competitor_page.domain = "www.example.com"
        mock_competitor.competitor_page.url = "https://www.example.com/other-page"

        with patch.object(
            crud_brief_competitors,
            "get_primary_competitors",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = [mock_competitor]

            result = await get_keyword_analysis_base(
                test_brief_with_tracked_page, db_session
            )

            assert result.competitors == [
                {
                    "position": 1,
                    "name": "www.example.com",
                    "url": "https://www.example.com/other-page",
                    "domestic": True,
                }
            ]

    @pytest.mark.asyncio
    async def test_domestic_found_truncates_list_to_that_position(
        self,
        db_session: AsyncSession,
        test_brief_with_tracked_page: Brief,
        mock_get_snapshot_analysis: AsyncMock,
    ) -> None:
        """Test that finding domestic truncates list to that position."""
        mock_get_snapshot_analysis.return_value = {"number": 10}

        mock_competitors = []
        for i in range(5):
            mock_competitor = AsyncMock()
            mock_competitor.competitor_page.page_metadata = {"position": i + 1}
            if i == 2:  # Position 3 is domestic
                mock_competitor.competitor_page.domain = "www.example.com"
                mock_competitor.competitor_page.url = "https://www.example.com/match"
            else:
                mock_competitor.competitor_page.domain = f"competitor{i}.com"
                mock_competitor.competitor_page.url = f"https://competitor{i}.com/page"
            mock_competitors.append(mock_competitor)

        with patch.object(
            crud_brief_competitors,
            "get_primary_competitors",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = mock_competitors

            result = await get_keyword_analysis_base(
                test_brief_with_tracked_page, db_session
            )

            assert len(result.competitors) == 3
            assert result.competitors[2]["domestic"] is True
            assert result.competitors[2]["name"] == "www.example.com"

    @pytest.mark.asyncio
    async def test_domestic_not_in_list_appends_domestic_entry(
        self,
        db_session: AsyncSession,
        test_brief_with_tracked_page: Brief,
        mock_get_snapshot_analysis: AsyncMock,
    ) -> None:
        """Test that domestic not in list appends domestic entry."""
        mock_get_snapshot_analysis.return_value = {"number": 3}

        mock_competitor = AsyncMock()
        mock_competitor.competitor_page.page_metadata = {"position": 1}
        mock_competitor.competitor_page.domain = "other.com"
        mock_competitor.competitor_page.url = "https://other.com/page"

        with patch.object(
            crud_brief_competitors,
            "get_primary_competitors",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = [mock_competitor]

            result = await get_keyword_analysis_base(
                test_brief_with_tracked_page, db_session
            )

            assert len(result.competitors) == 2
            assert result.competitors[0] == {
                "position": 1,
                "name": "other.com",
                "url": "https://other.com/page",
                "domestic": False,
            }
            assert result.competitors[1] == {
                "position": 3,
                "name": "www.example.com",
                "url": "https://www.example.com/test-page",
                "domestic": True,
            }

    @pytest.mark.asyncio
    async def test_no_domestic_url_does_not_append_domestic_entry(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
    ) -> None:
        """Test that missing domestic_url does not append entry."""
        mock_get_snapshot_analysis.return_value = {"number": 5}

        mock_competitor = AsyncMock()
        mock_competitor.competitor_page.page_metadata = {"position": 1}
        mock_competitor.competitor_page.domain = "competitor.com"
        mock_competitor.competitor_page.url = "https://competitor.com/page"

        with patch.object(
            crud_brief_competitors,
            "get_primary_competitors",
            new_callable=AsyncMock,
        ) as mock:
            mock.return_value = [mock_competitor]

            result = await get_keyword_analysis_base(
                test_brief_with_analysis_metadata, db_session
            )

            assert result.competitors == [
                {
                    "position": 1,
                    "name": "competitor.com",
                    "url": "https://competitor.com/page",
                    "domestic": False,
                }
            ]


class TestGetKeywordAnalysisBaseReturnValue:
    """Tests for return value structure."""

    @pytest.mark.asyncio
    async def test_keyword_number_1_is_false(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that keyword_number_1 is always False."""
        result = await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        assert result.keyword_number_1 is False

    @pytest.mark.asyncio
    async def test_full_response_matches_expected_structure(
        self,
        db_session: AsyncSession,
        test_brief_with_analysis_metadata: Brief,
        mock_get_snapshot_analysis: AsyncMock,
        mock_get_primary_competitors: AsyncMock,
    ) -> None:
        """Test that response matches expected KeywordAnalysisBase structure."""
        result = await get_keyword_analysis_base(
            test_brief_with_analysis_metadata, db_session
        )

        assert result == KeywordAnalysisBase(
            section_text="Keyword analysis for 'test keyword'",
            display=True,
            keyword_number_1=False,
            competitors=[],
            keyword_placement_suggestions=[],
            has_tracked_pages=False,
        )
