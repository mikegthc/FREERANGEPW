"""Tests for get_tracked_pages function.

Tests the data fetching logic for tracked pages from documents.
"""

from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.insights_tasks.data_fetching import get_tracked_pages
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import TrackedPageFactory
from tests.factories.seo import BriefFactory


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetTrackedPagesEmptyCases:
    """Tests for empty/not found scenarios."""

    async def test_returns_empty_list_when_no_tracked_pages_exist(
        self,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty list when document has no tracked pages."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=test_brief.id)

            assert result == []

    async def test_returns_empty_list_when_document_not_found(
        self,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty list when document_id doesn't exist."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=99999)

            assert result == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetTrackedPagesHappyPath:
    """Tests for successful data retrieval scenarios."""

    async def test_returns_single_tracked_page(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns tracked page when one exists for document."""
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/page",
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=test_brief.id)

            assert len(result) == 1
            assert result[0].id == tracked_page.id
            assert result[0].main_url == "https://example.com/page"

    async def test_returns_multiple_tracked_pages(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns all tracked pages when multiple exist for document."""
        tracked_page_1 = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/page-1",
        )
        tracked_page_2 = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/page-2",
        )
        db_session.add_all([tracked_page_1, tracked_page_2])
        await db_session.commit()
        await db_session.refresh(tracked_page_1)
        await db_session.refresh(tracked_page_2)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=test_brief.id)

            assert len(result) == 2
            result_urls = {tp.main_url for tp in result}
            assert result_urls == {"https://example.com/page-1", "https://example.com/page-2"}


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetTrackedPagesSoftDelete:
    """Tests for soft-delete filtering."""

    async def test_excludes_soft_deleted_tracked_pages(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Excludes tracked pages with is_deleted=True."""
        active_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/active",
            is_deleted=False,
        )
        deleted_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/deleted",
            is_deleted=True,
        )
        db_session.add_all([active_page, deleted_page])
        await db_session.commit()
        await db_session.refresh(active_page)
        await db_session.refresh(deleted_page)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=test_brief.id)

            assert len(result) == 1
            assert result[0].id == active_page.id
            assert result[0].main_url == "https://example.com/active"

    async def test_returns_empty_when_all_tracked_pages_deleted(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns empty list when all tracked pages are soft-deleted."""
        deleted_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            is_deleted=True,
        )
        db_session.add(deleted_page)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=test_brief.id)

            assert result == []


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetTrackedPagesIsolation:
    """Tests for document isolation."""

    async def test_only_returns_tracked_pages_for_specified_document(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
    ) -> None:
        """Only returns tracked pages belonging to the specified document."""
        brief_1 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief_2 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([brief_1, brief_2])
        await db_session.commit()
        await db_session.refresh(brief_1)
        await db_session.refresh(brief_2)

        tracked_page_1 = TrackedPageFactory.build(
            document=brief_1,
            tenant=test_tenant,
            main_url="https://example.com/brief-1-page",
        )
        tracked_page_2 = TrackedPageFactory.build(
            document=brief_2,
            tenant=test_tenant,
            main_url="https://example.com/brief-2-page",
        )
        db_session.add_all([tracked_page_1, tracked_page_2])
        await db_session.commit()
        await db_session.refresh(tracked_page_1)
        await db_session.refresh(tracked_page_2)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_tracked_pages(document_id=brief_1.id)

            assert len(result) == 1
            assert result[0].id == tracked_page_1.id
            assert result[0].main_url == "https://example.com/brief-1-page"
