"""Tests for BriefCompetitorCRUD operations.

This module tests the BriefCompetitor repository layer including get_by_brief, get_primary_competitors,
update_competitor_rank, add_or_update_competitor, and remove_competitor methods.
"""

from datetime import UTC, datetime
import pdb

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.brief import crud_brief_competitors
from tests.factories.seo import BriefFactory
from tests.factories.serp import BriefCompetitorFactory, CompetitorPageFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefCompetitorCRUD:
    """Test BriefCompetitorCRUD operations."""

    # ============================================================
    # get_by_brief tests
    # ============================================================

    async def test_get_by_brief_success(
        self,
        db_session: AsyncSession,
        test_brief_with_competitors,
    ):
        """Test returns competitors for a brief with competitor_page eagerly loaded."""
        competitors = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=test_brief_with_competitors.id
        )

        assert len(competitors) == 3
        # Verify competitor_page is eagerly loaded
        for competitor in competitors:
            assert competitor.competitor_page is not None
            assert competitor.competitor_page.url is not None

    async def test_get_by_brief_empty(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test returns empty list when brief has no competitors."""
        competitors = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=test_brief.id
        )

        assert len(competitors) == 0

    async def test_get_by_brief_limit_offset(
        self,
        db_session: AsyncSession,
        test_tenant_user,
    ):
        """Test respects skip and limit parameters."""
        # Create brief with 5 competitors
        brief = BriefFactory.build(
            tenant_id=test_tenant_user.tenant.id,
            created_by_id=test_tenant_user.user.id,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        for i in range(5):
            competitor_page = CompetitorPageFactory.build(
                url=f"https://paginated-competitor{i}.example.com/page",
                domain=f"paginated-competitor{i}.example.com",
            )

            brief_competitor = BriefCompetitorFactory.build(
                document=brief,
                competitor_page=competitor_page,
            )
            db_session.add(brief_competitor)
        await db_session.commit()

        # Test limiting and offsetting results
        competitors_result1 = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=brief.id, skip=0, limit=2
        )
        assert len(competitors_result1) == 2

        competitors_result2 = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=brief.id, skip=2, limit=2
        )
        assert len(competitors_result2) == 2

        competitors_result3 = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=brief.id, skip=4, limit=2
        )
        assert len(competitors_result3) == 1

    async def test_get_by_brief_nonexistent_brief(
        self,
        db_session: AsyncSession,
    ):
        """Test returns empty list for non-existent brief."""
        competitors = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=99999
        )

        assert len(competitors) == 0

    # ============================================================
    # get_primary_competitors tests
    # ============================================================

    async def test_get_primary_competitors_success(
        self,
        db_session: AsyncSession,
        test_brief_with_competitors,
    ):
        """Test returns only competitors with is_primary=True."""
        competitors = await test_brief_with_competitors.awaitable_attrs.competitors
        expected_primary = competitors[0].competitor_page.id
        primary_competitors = await crud_brief_competitors.get_primary_competitors(
            db_session, document_id=test_brief_with_competitors.id
        )

        assert len(primary_competitors) == 1
        assert primary_competitors[0].is_primary is True
        # Verify competitor_page is eagerly loaded
        assert primary_competitors[0].competitor_page.id == expected_primary

    async def test_get_primary_competitors_empty(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test returns empty when no primary competitors exist."""
        # Create brief with only non-primary competitors
        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        for i in range(3):
            competitor_page = CompetitorPageFactory.build(
                url=f"https://non-primary{i}.example.com/page",
                domain=f"non-primary{i}.example.com",
            )

            brief_competitor = BriefCompetitorFactory.build(
                document_id=brief.id,
                competitor_page=competitor_page,
                is_primary=False,
            )
            db_session.add(brief_competitor)

        await db_session.commit()

        primary_competitors = await crud_brief_competitors.get_primary_competitors(
            db_session, document_id=brief.id
        )

        assert len(primary_competitors) == 0

    async def test_get_primary_competitors_multiple(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test returns all primary competitors if multiple exist."""
        # Create brief with multiple primary competitors
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        for i in range(4):
            competitor_page = CompetitorPageFactory.build(
                url=f"https://multi-primary{i}.example.com/page",
                domain=f"multi-primary{i}.example.com",
            )

            # First 3 are primary
            brief_competitor = BriefCompetitorFactory.build(
                document=brief,
                competitor_page=competitor_page,
                is_primary=(i < 3),
            )
            db_session.add(brief_competitor)

        await db_session.commit()

        primary_competitors = await crud_brief_competitors.get_primary_competitors(
            db_session, document_id=brief.id
        )

        assert len(primary_competitors) == 3
        assert all(c.is_primary for c in primary_competitors)

    # ============================================================
    # update_competitor_rank tests
    # ============================================================

    async def test_update_competitor_rank_success(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test updates rank, latest_serp_check, last_seen, and adds to rank_history."""
        # Create brief and competitor

        competitor_page = CompetitorPageFactory.build()

        brief_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            latest_rank=10,
            competitor_metadata=None,
        )
        db_session.add(brief_competitor)
        await db_session.commit()

        before_update = datetime.now(UTC)

        # Update rank
        updated = await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            rank=5,
        )

        assert updated is not None
        assert updated.id == brief_competitor.id
        assert updated.latest_rank == 5
        assert updated.latest_serp_check is not None
        assert updated.latest_serp_check >= before_update
        assert updated.last_seen is not None
        assert updated.last_seen >= before_update

        # Check rank_history was added
        assert updated.competitor_metadata is not None
        assert "rank_history" in updated.competitor_metadata
        assert len(updated.competitor_metadata["rank_history"]) == 1
        assert updated.competitor_metadata["rank_history"][0]["rank"] == 5

    async def test_update_competitor_rank_nonexistent(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test returns None when competitor doesn't exist."""
        result = await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=0,
            rank=5,
        )

        assert result is None

    async def test_update_competitor_rank_preserves_metadata(
        self,
        db_session: AsyncSession,
        test_brief
    ):
        """Test existing metadata is preserved when adding rank_history."""
        # Create brief and competitor with existing metadata

        competitor_page = CompetitorPageFactory.build()

        existing_metadata = {
            "source": "serp",
            "custom_field": "custom_value",
        }

        brief_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            competitor_metadata=existing_metadata,
        )
        db_session.add(brief_competitor)
        await db_session.commit()

        # Update rank
        updated = await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            rank=3,
        )

        # Verify existing metadata is preserved
        assert updated is not None
        assert updated.competitor_metadata is not None
        assert updated.competitor_metadata["source"] == "serp"
        assert updated.competitor_metadata["custom_field"] == "custom_value"
        assert "rank_history" in updated.competitor_metadata

    async def test_update_competitor_rank_appends_to_history(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test multiple rank updates append to rank_history."""
        # Create brief and competitor
        competitor_page = CompetitorPageFactory.build()

        brief_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            competitor_metadata=None,
        )
        db_session.add(brief_competitor)
        await db_session.commit()
        await db_session.refresh(brief_competitor)

        # Update rank multiple times
        await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            rank=10,
        )

        await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            rank=8,
        )

        updated = await crud_brief_competitors.update_competitor_rank(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            rank=5,
        )

        # Verify all rank updates are in history
        assert updated is not None
        assert updated.competitor_metadata is not None
        assert "rank_history" in updated.competitor_metadata
        assert len(updated.competitor_metadata["rank_history"]) == 3
        ranks = [entry["rank"] for entry in updated.competitor_metadata["rank_history"]]
        assert ranks == [10, 8, 5]
        assert updated.latest_rank == 5

    # ============================================================
    # add_or_update_competitor tests
    # ============================================================

    async def test_add_competitor_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creates new BriefCompetitor record."""
        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        competitor_page = CompetitorPageFactory.build()
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        # Add new competitor
        competitor = await crud_brief_competitors.add_or_update_competitor(
            db_session,
            brief_id=brief.id,
            competitor_page_id=competitor_page.id,
            is_primary=True,
        )

        assert competitor is not None
        assert competitor.id is not None
        assert competitor.document_id == brief.id
        assert competitor.competitor_page_id == competitor_page.id
        assert competitor.is_primary is True

    async def test_add_competitor_with_source(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test creates with correct source value."""
        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        competitor_page = CompetitorPageFactory.build()
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        # Add with manual source
        competitor = await crud_brief_competitors.add_or_update_competitor(
            db_session,
            brief_id=brief.id,
            competitor_page_id=competitor_page.id,
            source="manual",
        )

        assert competitor.source == "manual"

    async def test_update_existing_competitor(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test updates is_primary and metadata when competitor exists."""

        competitor_page = CompetitorPageFactory.build()

        # Create existing competitor
        existing_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            is_primary=False,
            source="serp",
        )
        db_session.add(existing_competitor)
        await db_session.commit()
        await db_session.refresh(existing_competitor)

        original_id = existing_competitor.id

        before_update = datetime.now(UTC)

        # Update existing competitor
        updated = await crud_brief_competitors.add_or_update_competitor(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            is_primary=True,
            source="manual",
        )

        assert updated.id == original_id  # Same record
        assert updated.is_primary is True
        assert updated.last_seen >= before_update
        assert updated.competitor_metadata is not None
        assert "last_updated" in updated.competitor_metadata

    async def test_update_competitor_preserves_source_in_metadata(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test source is stored in competitor_metadata."""

        competitor_page = CompetitorPageFactory.build()

        # Create existing competitor
        existing_competitor = BriefCompetitorFactory.build(
            document=test_brief ,
            competitor_page=competitor_page,
            competitor_metadata={"existing_key": "existing_value"},
        )
        db_session.add(existing_competitor)
        await db_session.commit()
        await db_session.refresh(existing_competitor)

        # Update competitor with new source
        updated = await crud_brief_competitors.add_or_update_competitor(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
            source="suggested",
        )

        # Verify source is in metadata and existing data preserved
        assert updated is not None
        assert updated.competitor_metadata is not None
        assert "source" in updated.competitor_metadata
        assert "existing_key" in updated.competitor_metadata
        assert updated.competitor_metadata["source"] == "suggested"
        assert updated.competitor_metadata["existing_key"] == "existing_value"

    # ============================================================
    # remove_competitor tests
    # ============================================================

    async def test_remove_competitor_success(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test deletes competitor and returns True."""

        competitor_page = CompetitorPageFactory.build()

        brief_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
        )
        db_session.add(brief_competitor)
        await db_session.commit()
        await db_session.refresh(brief_competitor)

        # Remove competitor
        result = await crud_brief_competitors.remove_competitor(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=competitor_page.id,
        )

        assert result is True

        # Verify competitor is removed
        competitors = await crud_brief_competitors.get_by_brief(
            db_session, brief_id=test_brief.id
        )
        assert len(competitors) == 0

    async def test_remove_competitor_nonexistent(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test returns False when competitor doesn't exist."""
        result = await crud_brief_competitors.remove_competitor(
            db_session,
            brief_id=test_brief.id,
            competitor_page_id=0,
        )

        assert result is False
