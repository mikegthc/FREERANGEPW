"""Tests for fetch_keyword_and_heading_data function.

Tests the data fetching logic for keyword and heading data from briefs.
"""

from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.insights_tasks.data_fetching import fetch_keyword_and_heading_data
from src.app.models.seo import Brief
from tests.factories import (
    BriefKeywordFactory,
    KeywordFactory,
    PlacementFactory,
    TrackedPageFactory,
)
from tests.factories.seo import PageSnapshotFactory, SnapshotHeadingFactory


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchKeywordAndHeadingDataBasicCases:
    """Tests for basic edge cases and empty data scenarios."""

    async def test_returns_empty_when_no_brief_keywords(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty lists when document has no suggested keywords."""
        # Arrange - create tracked page and snapshot with headings but no keywords
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=1, text="Test Heading", position=0)
        db_session.add(heading)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert keyword_data == []
            assert heading_data == []
            assert tracked_page_id is None

    async def test_returns_empty_when_no_tracked_pages(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty lists when document has no tracked pages."""
        # Arrange - create keyword but no tracked page
        keyword = KeywordFactory.build(keyword_text="test keyword", volume=1000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=keyword,
            suggested=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert keyword_data == []
            assert heading_data == []
            assert tracked_page_id is None

    async def test_returns_tracked_page_id_but_empty_when_no_snapshot(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns tracked_page_id with empty lists when no snapshot exists."""
        # Arrange - create keyword and tracked page but no snapshot
        keyword = KeywordFactory.build(keyword_text="test keyword", volume=1000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=keyword,
            suggested=True,
        )
        db_session.add(brief_keyword)

        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert keyword_data == []
            assert heading_data == []
            assert tracked_page_id == tracked_page.id

    async def test_returns_tracked_page_id_but_empty_when_no_headings(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns tracked_page_id with empty lists when snapshot has no headings."""
        # Arrange - create keyword, tracked page, snapshot but no headings
        keyword = KeywordFactory.build(keyword_text="test keyword", volume=1000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=keyword,
            suggested=True,
        )
        db_session.add(brief_keyword)

        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert keyword_data == []
            assert heading_data == []
            assert tracked_page_id == tracked_page.id


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchKeywordAndHeadingDataHappyPath:
    """Tests for successful data fetching scenarios."""

    async def test_returns_keywords_and_headings_data(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns keyword and heading data when all data exists."""
        # Arrange
        keyword = KeywordFactory.build(keyword_text="seo optimization", volume=5000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=keyword,
            suggested=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()
        await db_session.refresh(brief_keyword)

        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(
            snapshot=snapshot,
            level=2,
            text="Section Title",
            position=0,
        )
        db_session.add(heading)
        await db_session.commit()
        await db_session.refresh(heading)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert keyword_data == [("seo optimization", brief_keyword.id)]
            assert heading_data == [("h2:Section Title", heading.id)]
            assert tracked_page_id == tracked_page.id

    async def test_keywords_ordered_by_volume_descending(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Keywords are returned ordered by volume descending."""
        # Arrange - create keywords with different volumes
        keyword_low = KeywordFactory.build(keyword_text="low volume", volume=100)
        keyword_high = KeywordFactory.build(keyword_text="high volume", volume=10000)
        keyword_mid = KeywordFactory.build(keyword_text="mid volume", volume=1000)
        db_session.add_all([keyword_low, keyword_high, keyword_mid])
        await db_session.commit()
        await db_session.refresh(keyword_low)
        await db_session.refresh(keyword_high)
        await db_session.refresh(keyword_mid)

        bk_low = BriefKeywordFactory.build(document=test_brief, keyword=keyword_low, suggested=True)
        bk_high = BriefKeywordFactory.build(document=test_brief, keyword=keyword_high, suggested=True)
        bk_mid = BriefKeywordFactory.build(document=test_brief, keyword=keyword_mid, suggested=True)
        db_session.add_all([bk_low, bk_high, bk_mid])
        await db_session.commit()
        await db_session.refresh(bk_low)
        await db_session.refresh(bk_high)
        await db_session.refresh(bk_mid)

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=1, text="Title", position=0)
        db_session.add(heading)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert - keywords should be ordered high -> mid -> low
            assert len(keyword_data) == 3
            assert keyword_data[0] == ("high volume", bk_high.id)
            assert keyword_data[1] == ("mid volume", bk_mid.id)
            assert keyword_data[2] == ("low volume", bk_low.id)

    async def test_heading_format_includes_level_prefix(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Headings are formatted as h{level}:{text}."""
        # Arrange
        keyword = KeywordFactory.build(keyword_text="test", volume=1000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(document=test_brief, keyword=keyword, suggested=True)
        db_session.add(brief_keyword)
        await db_session.commit()

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        # Create headings with different levels
        h1 = SnapshotHeadingFactory.build(snapshot=snapshot, level=1, text="Main Title", position=0)
        h2 = SnapshotHeadingFactory.build(snapshot=snapshot, level=2, text="Section", position=1)
        h3 = SnapshotHeadingFactory.build(snapshot=snapshot, level=3, text="Subsection", position=2)
        db_session.add_all([h1, h2, h3])
        await db_session.commit()
        await db_session.refresh(h1)
        await db_session.refresh(h2)
        await db_session.refresh(h3)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(test_brief.id)

            # Assert
            assert heading_data == [
                ("h1:Main Title", h1.id),
                ("h2:Section", h2.id),
                ("h3:Subsection", h3.id),
            ]


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchKeywordAndHeadingDataOnlyMissing:
    """Tests for only_missing parameter filtering."""

    async def test_only_missing_excludes_keywords_with_placements(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Keywords with active placements are excluded when only_missing=True."""
        # Arrange
        kw_with_placement = KeywordFactory.build(keyword_text="has placement", volume=5000)
        kw_without_placement = KeywordFactory.build(keyword_text="no placement", volume=3000)
        db_session.add_all([kw_with_placement, kw_without_placement])
        await db_session.commit()
        await db_session.refresh(kw_with_placement)
        await db_session.refresh(kw_without_placement)

        bk_with = BriefKeywordFactory.build(document=test_brief, keyword=kw_with_placement, suggested=True)
        bk_without = BriefKeywordFactory.build(document=test_brief, keyword=kw_without_placement, suggested=True)
        db_session.add_all([bk_with, bk_without])
        await db_session.commit()
        await db_session.refresh(bk_with)
        await db_session.refresh(bk_without)

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=2, text="Heading", position=0)
        db_session.add(heading)
        await db_session.commit()
        await db_session.refresh(heading)

        # Create placement for one keyword
        placement = PlacementFactory.build(
            brief_keyword=bk_with,
            heading=heading,
            tracked_page=tracked_page,
            keyword=kw_with_placement,
            is_deleted=False,
        )
        db_session.add(placement)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
                test_brief.id, only_missing=True
            )

            # Assert - only keyword without placement should be returned
            assert keyword_data == [("no placement", bk_without.id)]

    async def test_only_missing_includes_keywords_without_placements(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Keywords without placements are included when only_missing=True."""
        # Arrange
        keyword1 = KeywordFactory.build(keyword_text="keyword one", volume=5000)
        keyword2 = KeywordFactory.build(keyword_text="keyword two", volume=3000)
        db_session.add_all([keyword1, keyword2])
        await db_session.commit()
        await db_session.refresh(keyword1)
        await db_session.refresh(keyword2)

        bk1 = BriefKeywordFactory.build(document=test_brief, keyword=keyword1, suggested=True)
        bk2 = BriefKeywordFactory.build(document=test_brief, keyword=keyword2, suggested=True)
        db_session.add_all([bk1, bk2])
        await db_session.commit()
        await db_session.refresh(bk1)
        await db_session.refresh(bk2)

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=1, text="Title", position=0)
        db_session.add(heading)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
                test_brief.id, only_missing=True
            )

            # Assert - both keywords should be returned (ordered by volume desc)
            assert len(keyword_data) == 2
            assert keyword_data[0] == ("keyword one", bk1.id)
            assert keyword_data[1] == ("keyword two", bk2.id)

    async def test_only_missing_returns_empty_when_all_have_placements(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty keyword list when all keywords have placements."""
        # Arrange
        keyword = KeywordFactory.build(keyword_text="has placement", volume=5000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(document=test_brief, keyword=keyword, suggested=True)
        db_session.add(brief_keyword)
        await db_session.commit()
        await db_session.refresh(brief_keyword)

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=2, text="Heading", position=0)
        db_session.add(heading)
        await db_session.commit()
        await db_session.refresh(heading)

        # Create placement
        placement = PlacementFactory.build(
            brief_keyword=brief_keyword,
            heading=heading,
            tracked_page=tracked_page,
            keyword=keyword,
            is_deleted=False,
        )
        db_session.add(placement)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
                test_brief.id, only_missing=True
            )

            # Assert - no keywords should be returned since all have placements
            # But headings should still be returned, and tracked_page_id should still be set
            # Actually, looking at the function code, if no keywords pass the filter,
            # the early return at line 86-87 will trigger
            assert keyword_data == []
            assert heading_data == []
            assert tracked_page_id is None

    async def test_only_missing_excludes_deleted_placements(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Deleted placements are not counted - keyword is still considered missing."""
        # Arrange
        keyword = KeywordFactory.build(keyword_text="has deleted placement", volume=5000)
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(document=test_brief, keyword=keyword, suggested=True)
        db_session.add(brief_keyword)
        await db_session.commit()
        await db_session.refresh(brief_keyword)

        tracked_page = TrackedPageFactory.build(document=test_brief, tenant=test_brief.tenant)
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        snapshot = PageSnapshotFactory.build(tracked_page=tracked_page)
        db_session.add(snapshot)
        await db_session.commit()
        await db_session.refresh(snapshot)

        heading = SnapshotHeadingFactory.build(snapshot=snapshot, level=2, text="Heading", position=0)
        db_session.add(heading)
        await db_session.commit()
        await db_session.refresh(heading)

        # Create DELETED placement
        placement = PlacementFactory.build(
            brief_keyword=brief_keyword,
            heading=heading,
            tracked_page=tracked_page,
            keyword=keyword,
            is_deleted=True,
        )
        db_session.add(placement)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            # Act
            keyword_data, heading_data, tracked_page_id = await fetch_keyword_and_heading_data(
                test_brief.id, only_missing=True
            )

            # Assert - keyword should be returned since placement is deleted
            assert keyword_data == [("has deleted placement", brief_keyword.id)]
            assert heading_data == [("h2:Heading", heading.id)]
            assert tracked_page_id == tracked_page.id
