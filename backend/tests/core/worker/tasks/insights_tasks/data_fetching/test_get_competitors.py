"""Tests for get_competitors function.

Tests the data fetching logic for competitors from briefs.
"""

from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.insights_tasks.data_fetching import get_competitors
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import BriefCompetitorFactory, CompetitorPageFactory
from tests.factories.seo import BriefFactory


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetCompetitorsEmptyCases:
    """Tests for empty/not found scenarios."""

    async def test_returns_empty_sequence_when_no_competitors_exist(
        self,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty sequence when document has no competitors."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=test_brief.id)

            assert list(result) == []

    async def test_returns_empty_sequence_when_document_not_found(
        self,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty sequence when document_id doesn't exist."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=99999)

            assert list(result) == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetCompetitorsHappyPath:
    """Tests for successful data retrieval scenarios."""

    async def test_returns_single_competitor(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns competitor when one exists for document."""
        competitor_page = CompetitorPageFactory.build(
            url="https://competitor.example.com/page",
            domain="competitor.example.com",
        )
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        brief_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            is_primary=True,
        )
        db_session.add(brief_competitor)
        await db_session.commit()
        await db_session.refresh(brief_competitor)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=test_brief.id)

            result_list = list(result)
            assert len(result_list) == 1
            assert result_list[0].id == brief_competitor.id
            assert result_list[0].is_primary is True

    async def test_returns_multiple_competitors(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns all competitors when multiple exist for document."""
        competitor_page_1 = CompetitorPageFactory.build(
            url="https://competitor1.example.com/page",
        )
        competitor_page_2 = CompetitorPageFactory.build(
            url="https://competitor2.example.com/page",
        )
        db_session.add_all([competitor_page_1, competitor_page_2])
        await db_session.commit()
        await db_session.refresh(competitor_page_1)
        await db_session.refresh(competitor_page_2)

        brief_competitor_1 = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page_1,
            is_primary=True,
        )
        brief_competitor_2 = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page_2,
            is_primary=False,
        )
        db_session.add_all([brief_competitor_1, brief_competitor_2])
        await db_session.commit()
        await db_session.refresh(brief_competitor_1)
        await db_session.refresh(brief_competitor_2)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=test_brief.id)

            result_list = list(result)
            assert len(result_list) == 2
            result_ids = {c.id for c in result_list}
            assert result_ids == {brief_competitor_1.id, brief_competitor_2.id}


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetCompetitorsSoftDelete:
    """Tests for soft-delete filtering."""

    async def test_excludes_soft_deleted_competitors(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Excludes competitors with is_deleted=True."""
        active_page = CompetitorPageFactory.build(url="https://active.example.com/page")
        deleted_page = CompetitorPageFactory.build(url="https://deleted.example.com/page")
        db_session.add_all([active_page, deleted_page])
        await db_session.commit()
        await db_session.refresh(active_page)
        await db_session.refresh(deleted_page)

        active_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=active_page,
            is_deleted=False,
        )
        deleted_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=deleted_page,
            is_deleted=True,
        )
        db_session.add_all([active_competitor, deleted_competitor])
        await db_session.commit()
        await db_session.refresh(active_competitor)
        await db_session.refresh(deleted_competitor)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=test_brief.id)

            result_list = list(result)
            assert len(result_list) == 1
            assert result_list[0].id == active_competitor.id

    async def test_returns_empty_when_all_competitors_deleted(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty sequence when all competitors are soft-deleted."""
        competitor_page = CompetitorPageFactory.build()
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        deleted_competitor = BriefCompetitorFactory.build(
            document=test_brief,
            competitor_page=competitor_page,
            is_deleted=True,
        )
        db_session.add(deleted_competitor)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=test_brief.id)

            assert list(result) == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetCompetitorsIsolation:
    """Tests for document isolation."""

    async def test_only_returns_competitors_for_specified_document(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
    ) -> None:
        """Only returns competitors belonging to the specified document."""
        brief_1 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief_2 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([brief_1, brief_2])
        await db_session.commit()
        await db_session.refresh(brief_1)
        await db_session.refresh(brief_2)

        competitor_page_1 = CompetitorPageFactory.build(url="https://comp1.example.com")
        competitor_page_2 = CompetitorPageFactory.build(url="https://comp2.example.com")
        db_session.add_all([competitor_page_1, competitor_page_2])
        await db_session.commit()
        await db_session.refresh(competitor_page_1)
        await db_session.refresh(competitor_page_2)

        brief_competitor_1 = BriefCompetitorFactory.build(
            document=brief_1,
            competitor_page=competitor_page_1,
        )
        brief_competitor_2 = BriefCompetitorFactory.build(
            document=brief_2,
            competitor_page=competitor_page_2,
        )
        db_session.add_all([brief_competitor_1, brief_competitor_2])
        await db_session.commit()
        await db_session.refresh(brief_competitor_1)
        await db_session.refresh(brief_competitor_2)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_competitors(document_id=brief_1.id)

            result_list = list(result)
            assert len(result_list) == 1
            assert result_list[0].id == brief_competitor_1.id
