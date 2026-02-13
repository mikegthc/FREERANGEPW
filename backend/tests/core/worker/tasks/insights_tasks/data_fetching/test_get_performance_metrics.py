"""Tests for get_performance_metrics function.

Tests the data fetching logic for performance metrics from briefs.
"""

from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.insights_tasks.data_fetching import get_performance_metrics
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import PerformanceMetricsFactory, TrackedPageFactory
from tests.factories.seo import BriefFactory


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetPerformanceMetricsNotFound:
    """Tests for not found scenarios."""

    async def test_returns_none_when_no_tracked_pages_exist(
        self,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns None when document has no tracked pages."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=test_brief.id)

            assert result is None

    async def test_returns_none_when_document_not_found(
        self,
        mock_optimized_transaction,
    ) -> None:
        """Returns None when document_id doesn't exist."""
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=99999)

            assert result is None

    async def test_returns_none_when_tracked_page_has_no_metrics(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns None when tracked page exists but has no performance metrics."""
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=test_brief.id)

            assert result is None


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetPerformanceMetricsHappyPath:
    """Tests for successful data retrieval scenarios."""

    async def test_returns_performance_metrics_when_exists(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns performance metrics when they exist for document's tracked page."""
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        performance_metrics = PerformanceMetricsFactory.build(
            tracked_page=tracked_page,
            impressions=5000,
            clicks=250,
            ctr=5.0,
            position=3.5,
        )
        db_session.add(performance_metrics)
        await db_session.commit()
        await db_session.refresh(performance_metrics)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=test_brief.id)

            assert result is not None
            assert result.id == performance_metrics.id
            assert result.impressions == 5000
            assert result.clicks == 250
            assert result.ctr == 5.0
            assert result.position == 3.5


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetPerformanceMetricsLatestOrdering:
    """Tests for returning latest metrics by created_at."""

    async def test_returns_latest_metrics_when_multiple_exist(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns the most recent performance metrics by created_at."""
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        # Create older metrics
        older_metrics = PerformanceMetricsFactory.build(
            tracked_page=tracked_page,
            impressions=1000,
            clicks=50,
        )
        db_session.add(older_metrics)
        await db_session.commit()
        await db_session.refresh(older_metrics)

        # Create newer metrics
        newer_metrics = PerformanceMetricsFactory.build(
            tracked_page=tracked_page,
            impressions=2000,
            clicks=100,
        )
        db_session.add(newer_metrics)
        await db_session.commit()
        await db_session.refresh(newer_metrics)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=test_brief.id)

            # Should return the newer metrics (created later)
            assert result is not None
            assert result.id == newer_metrics.id
            assert result.impressions == 2000
            assert result.clicks == 100


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetPerformanceMetricsMultipleTrackedPages:
    """Tests for documents with multiple tracked pages."""

    async def test_returns_latest_metrics_across_all_tracked_pages(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
        mock_optimized_transaction,
    ) -> None:
        """Returns latest metrics from any tracked page of the document."""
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

        # Create older metrics on page 1
        older_metrics = PerformanceMetricsFactory.build(
            tracked_page=tracked_page_1,
            impressions=1000,
        )
        db_session.add(older_metrics)
        await db_session.commit()
        await db_session.refresh(older_metrics)

        # Create newer metrics on page 2
        newer_metrics = PerformanceMetricsFactory.build(
            tracked_page=tracked_page_2,
            impressions=3000,
        )
        db_session.add(newer_metrics)
        await db_session.commit()
        await db_session.refresh(newer_metrics)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=test_brief.id)

            # Should return the newer metrics from page 2
            assert result is not None
            assert result.id == newer_metrics.id
            assert result.impressions == 3000


@pytest.mark.integration
@pytest.mark.asyncio
class TestGetPerformanceMetricsIsolation:
    """Tests for document isolation."""

    async def test_only_returns_metrics_for_specified_document(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
        mock_optimized_transaction,
    ) -> None:
        """Only returns metrics from tracked pages of the specified document."""
        brief_1 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief_2 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([brief_1, brief_2])
        await db_session.commit()
        await db_session.refresh(brief_1)
        await db_session.refresh(brief_2)

        tracked_page_1 = TrackedPageFactory.build(
            document=brief_1,
            tenant=test_tenant,
        )
        tracked_page_2 = TrackedPageFactory.build(
            document=brief_2,
            tenant=test_tenant,
        )
        db_session.add_all([tracked_page_1, tracked_page_2])
        await db_session.commit()
        await db_session.refresh(tracked_page_1)
        await db_session.refresh(tracked_page_2)

        metrics_1 = PerformanceMetricsFactory.build(
            tracked_page=tracked_page_1,
            impressions=1000,
        )
        metrics_2 = PerformanceMetricsFactory.build(
            tracked_page=tracked_page_2,
            impressions=9999,
        )
        db_session.add_all([metrics_1, metrics_2])
        await db_session.commit()
        await db_session.refresh(metrics_1)
        await db_session.refresh(metrics_2)

        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await get_performance_metrics(document_id=brief_1.id)

            assert result is not None
            assert result.id == metrics_1.id
            assert result.impressions == 1000
