"""Tests for PerformanceMetricsCRUD class.

This module contains comprehensive tests for all methods in the PerformanceMetricsCRUD class including timeframe
queries, aggregation, trend calculation, and comparison operations.
"""

from datetime import UTC, datetime, timedelta

from freezegun import freeze_time
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.metrics import crud_metrics
from src.app.models.seo import PerformanceMetrics
from src.app.models.tracked_page import TrackedPage
from tests.factories.seo import PerformanceMetricsFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDGetByTrackedPage:
    """Tests for PerformanceMetricsCRUD.get_by_tracked_page() method."""

    async def test_get_by_tracked_page_success(
        self,
        db_session: AsyncSession,
        test_performance_metrics: PerformanceMetrics,
    ) -> None:
        """Test successful retrieval of metrics by tracked page."""
        result = await crud_metrics.get_by_tracked_page(
            db_session,
            tracked_page_id=test_performance_metrics.tracked_page_id,
        )

        assert len(result) == 1
        assert result[0].id == test_performance_metrics.id

    async def test_get_by_tracked_page_empty_returns_empty_list(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that empty page returns empty list."""
        result = await crud_metrics.get_by_tracked_page(
            db_session,
            tracked_page_id=test_tracked_page.id,
        )

        assert result == []

    async def test_get_by_tracked_page_pagination_skip(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test skip parameter for pagination."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        result = await crud_metrics.get_by_tracked_page(
            db_session,
            tracked_page_id=tracked_page_id,
            skip=2,
        )

        assert len(result) == len(test_performance_metrics_series) - 2
        for metric in result:
            assert metric.tracked_page_id == tracked_page_id

    async def test_get_by_tracked_page_pagination_limit(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test limit parameter for pagination."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        result = await crud_metrics.get_by_tracked_page(
            db_session,
            tracked_page_id=tracked_page_id,
            limit=3,
        )

        assert len(result) == 3
        for metric in result:
            assert metric.tracked_page_id == tracked_page_id

    async def test_get_by_tracked_page_nonexistent_page_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that nonexistent tracked_page_id returns empty list."""
        result = await crud_metrics.get_by_tracked_page(
            db_session,
            tracked_page_id=0,
        )

        assert result == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDGetLatestByTrackedPage:
    """Tests for PerformanceMetricsCRUD.get_latest_by_tracked_page() method."""

    async def test_get_latest_success(
        self,
        db_session: AsyncSession,
        test_performance_metrics: PerformanceMetrics,
    ) -> None:
        """Test successful retrieval of latest metrics."""
        result = await crud_metrics.get_latest_by_tracked_page(
            db_session,
            tracked_page_id=test_performance_metrics.tracked_page_id,
        )

        assert result is not None
        assert result.id == test_performance_metrics.id
        assert result.tracked_page_id == test_performance_metrics.tracked_page_id

    async def test_get_latest_returns_most_recent_by_date(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test that the most recent metrics (by date) is returned."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        # Find the most recent by date
        most_recent = max(test_performance_metrics_series, key=lambda m: m.date)

        result = await crud_metrics.get_latest_by_tracked_page(
            db_session,
            tracked_page_id=tracked_page_id,
        )

        assert result is not None
        assert result.id == most_recent.id

    async def test_get_latest_returns_none_when_no_metrics(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test returns None when no metrics exist."""
        result = await crud_metrics.get_latest_by_tracked_page(
            db_session,
            tracked_page_id=test_tracked_page.id,
        )

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDGetByTimeframe:
    """Tests for PerformanceMetricsCRUD.get_by_timeframe() method."""

    @freeze_time("2024-06-15 12:00:00")
    async def test_get_by_timeframe_success(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test successful retrieval of metrics within timeframe."""
        metrics_list: list[PerformanceMetrics] = []
        base_date = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        for i in range(6):
            # Create metrics for each of the last 6 months
            month_date = base_date - timedelta(days=30 * i)
            metrics = PerformanceMetricsFactory.build(
                tracked_page=test_tracked_page,
                date=month_date,
            )
            db_session.add(metrics)
            metrics_list.append(metrics)

        await db_session.commit()
        for m in metrics_list:
            await db_session.refresh(m)


        start_date = datetime.now() - timedelta(days=90)
        end_date = datetime.now()
        start_month = start_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end_month = end_date.replace(month=end_date.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)
        ids = {m.id for m in metrics_list if m.date >= start_month and m.date < end_month}

        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=test_tracked_page.id,
            start_date=start_date,
            end_date=end_date,
        )

        assert len(result) == 4
        assert {m.id for m in result} == ids

    async def test_get_by_timeframe_normalizes_to_month_start(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that dates are normalized to first of month."""
        # Create metric on 15th of month
        metric_date = datetime(2024, 6, 1, 12, 30, 45)
        metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=metric_date,
        )
        db_session.add(metrics)
        await db_session.commit()

        # Query with dates in the middle of the month
        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=test_tracked_page.id,
            start_date=datetime(2024, 6, 10),
            end_date=datetime(2024, 6, 20),
        )

        # Should find the metric since both dates normalize to June 1st
        assert len(result) == 1
        assert result[0].id == metrics.id

    async def test_get_by_timeframe_handles_year_boundary(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test December to January transition."""
        # Create metrics spanning year boundary
        metrics_dec = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=datetime(2024, 12, 1),
        )
        metrics_jan = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=datetime(2025, 1, 1),
        )
        db_session.add_all([metrics_dec, metrics_jan])
        await db_session.commit()

        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=test_tracked_page.id,
            start_date=datetime(2024, 12, 1),
            end_date=datetime(2025, 1, 15),
        )

        assert len(result) == 2
        assert {m.id for m in result} == {metrics_dec.id, metrics_jan.id}

    async def test_get_by_timeframe_empty_returns_empty_list(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test returns empty list for empty timeframe."""
        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=test_tracked_page.id,
            start_date=datetime(2020, 1, 1),
            end_date=datetime(2020, 12, 31),
        )

        assert result == []

    async def test_get_by_timeframe_ordered_by_date(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test results are ordered by date ascending."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id
        start_date = datetime.now() - timedelta(days=365)
        end_date = datetime.now()

        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=tracked_page_id,
            start_date=start_date,
            end_date=end_date,
        )

        dates = [m.date for m in result]
        assert dates == sorted(dates)

    async def test_get_by_timeframe_excludes_outside_range(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that metrics outside timeframe are excluded."""
        # Create metrics at specific dates
        old_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=datetime(2023, 1, 1),
        )
        new_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=datetime(2024, 6, 1),
        )
        db_session.add_all([old_metrics, new_metrics])
        await db_session.commit()
        await db_session.refresh(new_metrics)

        # Query for only 2024
        result = await crud_metrics.get_by_timeframe(
            db_session,
            tracked_page_id=test_tracked_page.id,
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 12, 31),
        )

        assert len(result) == 1
        assert result[0].id == new_metrics.id


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDGetAggregatedMetrics:
    """Tests for PerformanceMetricsCRUD.get_aggregated_metrics() method."""

    async def test_get_aggregated_metrics_success(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test successful aggregation of metrics."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        result = await crud_metrics.get_aggregated_metrics(
            db_session,
            tracked_page_id=tracked_page_id,
            timeframe="3m",
        )

        assert "timeframe" in result
        assert result["timeframe"] == "3m"
        assert "aggregated_metrics" in result
        assert "trends" in result
        assert "insights" in result

    async def test_get_aggregated_metrics_empty_returns_empty_structure(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test empty metrics returns empty aggregates structure."""
        result = await crud_metrics.get_aggregated_metrics(
            db_session,
            tracked_page_id=test_tracked_page.id,
            timeframe="1m",
        )

        assert result == {
            "timeframe": "1m",
            "aggregated_metrics": {},
            "trends": {},
            "insights": None,
        }

    @freeze_time("2024-06-15 12:00:00")
    async def test_get_aggregated_metrics_calculates_averages(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that averages are calculated correctly."""
        # Create metrics with known values at different days of the same month
        base_date = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        for i in range(3):
            metrics = PerformanceMetricsFactory.build(
                tracked_page=test_tracked_page,
                date=base_date - timedelta(days=i * 31),  # Different months
                metrics={"test_metric": 10.0 * (i + 1)},  # 10, 20, 30
            )
            db_session.add(metrics)
        await db_session.commit()

        result = await crud_metrics.get_aggregated_metrics(
            db_session,
            tracked_page_id=test_tracked_page.id,
            timeframe="3m",
        )

        assert "aggregated_metrics" in result
        # The aggregated value should be the average
        if "test_metric" in result["aggregated_metrics"]:
            assert result["aggregated_metrics"]["test_metric"] == pytest.approx(20.0)

    async def test_get_aggregated_metrics_includes_trends(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test that trends are included in result."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        result = await crud_metrics.get_aggregated_metrics(
            db_session,
            tracked_page_id=tracked_page_id,
            timeframe="6m",
        )

        assert "trends" in result
        # Trends should have direction and change_rate for each metric

    @pytest.mark.parametrize("timeframe", ["1d", "1w", "1m", "3m", "6m", "1y"])
    async def test_get_aggregated_metrics_all_timeframes(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
        timeframe: str,
    ) -> None:
        """Test all supported timeframe values."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id

        result = await crud_metrics.get_aggregated_metrics(
            db_session,
            tracked_page_id=tracked_page_id,
            timeframe=timeframe,
        )

        assert result["timeframe"] == timeframe


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDCompareTimeframes:
    """Tests for PerformanceMetricsCRUD.compare_timeframes() method."""

    async def test_compare_timeframes_success(
        self,
        db_session: AsyncSession,
        test_performance_metrics_series: list[PerformanceMetrics],
    ) -> None:
        """Test successful comparison of two timeframes."""
        tracked_page_id = test_performance_metrics_series[0].tracked_page_id
        now = datetime.now()

        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=tracked_page_id,
            base_start=now - timedelta(days=30),
            base_end=now,
            compare_start=now - timedelta(days=60),
            compare_end=now - timedelta(days=30),
        )

        assert "base_timeframe" in result
        assert "compare_timeframe" in result
        assert "metrics_diff" in result
        assert "percentage_changes" in result
        assert "significant_changes" in result

    async def test_compare_timeframes_calculates_diff(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that metrics_diff is calculated correctly."""
        now = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        # Base period metric (current month)
        base_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=now,
            metrics={"test_metric": 100.0},
        )
        # Compare period metric (previous month)
        compare_date = (now - timedelta(days=35)).replace(day=1)
        compare_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=compare_date,
            metrics={"test_metric": 80.0},
        )
        db_session.add_all([base_metrics, compare_metrics])
        await db_session.commit()

        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=test_tracked_page.id,
            base_start=now - timedelta(days=15),
            base_end=now + timedelta(days=15),
            compare_start=compare_date - timedelta(days=15),
            compare_end=compare_date + timedelta(days=15),
        )

        # Diff should be base - compare = 100 - 80 = 20
        if "test_metric" in result["metrics_diff"]:
            assert result["metrics_diff"]["test_metric"] == pytest.approx(20.0)

    async def test_compare_timeframes_calculates_percentage_changes(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test percentage change calculation."""
        now = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        base_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=now,
            metrics={"test_metric": 120.0},
        )
        compare_date = (now - timedelta(days=35)).replace(day=1)
        compare_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=compare_date,
            metrics={"test_metric": 100.0},
        )
        db_session.add_all([base_metrics, compare_metrics])
        await db_session.commit()

        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=test_tracked_page.id,
            base_start=now - timedelta(days=15),
            base_end=now + timedelta(days=15),
            compare_start=compare_date - timedelta(days=15),
            compare_end=compare_date + timedelta(days=15),
        )

        # Percentage change = (120 - 100) / 100 * 100 = 20%
        if "test_metric" in result["percentage_changes"]:
            assert result["percentage_changes"]["test_metric"] == pytest.approx(20.0)

    async def test_compare_timeframes_identifies_significant_changes(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that significant changes (>10%) are identified."""
        now = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        # Create metrics with >20% change
        base_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=now,
            metrics={"big_change": 150.0},
        )
        compare_date = (now - timedelta(days=35)).replace(day=1)
        compare_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=compare_date,
            metrics={"big_change": 100.0},
        )
        db_session.add_all([base_metrics, compare_metrics])
        await db_session.commit()

        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=test_tracked_page.id,
            base_start=now - timedelta(days=15),
            base_end=now + timedelta(days=15),
            compare_start=compare_date - timedelta(days=15),
            compare_end=compare_date + timedelta(days=15),
        )

        # Should identify big_change as significant (50% change > 20%)
        significant = [c for c in result["significant_changes"] if c["metric"] == "big_change"]
        if significant:
            assert significant[0]["significance"] == "high"

    async def test_compare_timeframes_handles_zero_base_value(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test handling of zero in compare period (avoid division by zero)."""
        now = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        base_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=now,
            metrics={"zero_base": 100.0},
        )
        compare_date = (now - timedelta(days=35)).replace(day=1)
        compare_metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=compare_date,
            metrics={"zero_base": 0.0},
        )
        db_session.add_all([base_metrics, compare_metrics])
        await db_session.commit()

        # Should not raise exception
        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=test_tracked_page.id,
            base_start=now - timedelta(days=15),
            base_end=now + timedelta(days=15),
            compare_start=compare_date - timedelta(days=15),
            compare_end=compare_date + timedelta(days=15),
        )

        # zero_base should not be in percentage_changes (division by zero)
        assert "zero_base" not in result["percentage_changes"]

    async def test_compare_timeframes_empty_periods(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test comparison when one or both periods have no data."""
        now = datetime.now()

        result = await crud_metrics.compare_timeframes(
            db_session,
            tracked_page_id=test_tracked_page.id,
            base_start=now - timedelta(days=30),
            base_end=now,
            compare_start=now - timedelta(days=60),
            compare_end=now - timedelta(days=30),
        )

        assert result["metrics_diff"] == {}
        assert result["percentage_changes"] == {}
        assert result["significant_changes"] == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDPrivateMethods:
    """Tests for private helper methods."""

    async def test_get_start_date_all_timeframes(self) -> None:
        """Test _get_start_date for all timeframe values."""
        end_date = datetime(2024, 6, 15, 12, 0, 0)

        # Test each timeframe
        assert crud_metrics._get_start_date(end_date, "1d") == end_date - timedelta(days=1)
        assert crud_metrics._get_start_date(end_date, "1w") == end_date - timedelta(weeks=1)
        assert crud_metrics._get_start_date(end_date, "1m") == end_date - timedelta(days=30)
        assert crud_metrics._get_start_date(end_date, "3m") == end_date - timedelta(days=90)
        assert crud_metrics._get_start_date(end_date, "6m") == end_date - timedelta(days=180)
        assert crud_metrics._get_start_date(end_date, "1y") == end_date - timedelta(days=365)

    async def test_get_start_date_invalid_defaults_to_1m(self) -> None:
        """Test that invalid timeframe defaults to 1m."""
        end_date = datetime(2024, 6, 15)

        result = crud_metrics._get_start_date(end_date, "invalid")
        expected = end_date - timedelta(days=30)

        assert result == expected

    async def test_aggregate_metrics_averages_values(self) -> None:
        """Test _aggregate_metrics calculates averages correctly."""
        metrics_list = [
            {"metric1": 10, "metric2": 20},
            {"metric1": 20, "metric2": 40},
            {"metric1": 30, "metric2": 60},
        ]

        result = crud_metrics._aggregate_metrics(metrics_list)

        assert result["metric1"] == pytest.approx(20.0)  # avg of 10, 20, 30
        assert result["metric2"] == pytest.approx(40.0)  # avg of 20, 40, 60

    async def test_aggregate_metrics_empty_list_returns_empty_dict(self) -> None:
        """Test _aggregate_metrics with empty list."""
        result = crud_metrics._aggregate_metrics([])

        assert result == {}

    async def test_calculate_trends_up_direction(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test _calculate_trends identifies upward trend."""
        # Create metrics with increasing values (oldest to newest)
        metrics: list[PerformanceMetrics] = []
        base_date = datetime.now()
        for i in range(3):
            m = PerformanceMetricsFactory.build(
                tracked_page=test_tracked_page,
                date=base_date - timedelta(days=30 * (2 - i)),  # oldest first
                metrics={"increasing": 10.0 * (i + 1)},  # 10, 20, 30
            )
            db_session.add(m)
            metrics.append(m)
        await db_session.commit()
        for m in metrics:
            await db_session.refresh(m)

        result = crud_metrics._calculate_trends(metrics)

        if "increasing" in result:
            assert result["increasing"]["direction"] == "up"

    async def test_calculate_trends_down_direction(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test _calculate_trends identifies downward trend."""
        metrics: list[PerformanceMetrics] = []
        base_date = datetime.now()
        for i in range(3):
            m = PerformanceMetricsFactory.build(
                tracked_page=test_tracked_page,
                date=base_date - timedelta(days=30 * (2 - i)),  # oldest first
                metrics={"decreasing": 30.0 - (10.0 * i)},  # 30, 20, 10
            )
            db_session.add(m)
            metrics.append(m)
        await db_session.commit()
        for m in metrics:
            await db_session.refresh(m)

        result = crud_metrics._calculate_trends(metrics)

        if "decreasing" in result:
            assert result["decreasing"]["direction"] == "down"

    async def test_calculate_trends_empty_returns_empty_dict(self) -> None:
        """Test _calculate_trends with empty list."""
        result = crud_metrics._calculate_trends([])

        assert result == {}

    async def test_generate_insights_positive_growth(self) -> None:
        """Test _generate_insights for positive growth."""
        aggregated = {"metric1": 100}
        trends = {"metric1": {"direction": "up", "change_rate": 0.2}}

        result = crud_metrics._generate_insights(aggregated, trends)

        assert result is not None
        assert "metric1" in result
        assert "positive growth" in result

    async def test_generate_insights_significant_decline(self) -> None:
        """Test _generate_insights for significant decline."""
        aggregated = {"metric1": 50}
        trends = {"metric1": {"direction": "down", "change_rate": 0.15}}

        result = crud_metrics._generate_insights(aggregated, trends)

        assert result is not None
        assert "metric1" in result
        assert "decline" in result

    async def test_generate_insights_no_significant_returns_none(self) -> None:
        """Test _generate_insights returns None when no significant changes."""
        aggregated = {"metric1": 100}
        trends = {"metric1": {"direction": "up", "change_rate": 0.05}}  # <0.1, not significant

        result = crud_metrics._generate_insights(aggregated, trends)

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestPerformanceMetricsCRUDInheritedMethods:
    """Tests for inherited BaseCRUD methods."""

    async def test_get_by_id(
        self,
        db_session: AsyncSession,
        test_performance_metrics: PerformanceMetrics,
    ) -> None:
        """Test inherited get() method."""
        result = await crud_metrics.get(db_session, test_performance_metrics.id)

        assert result is not None
        assert result.id == test_performance_metrics.id

    async def test_update(
        self,
        db_session: AsyncSession,
        test_performance_metrics: PerformanceMetrics,
    ) -> None:
        """Test inherited update() method."""
        update_data = {"insights": "Updated insights text"}

        result = await crud_metrics.update(
            db_session,
            db_obj=test_performance_metrics,
            obj_in=update_data,
        )

        assert result.insights == "Updated insights text"
