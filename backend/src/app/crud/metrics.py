from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
import statistics
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.crud_base import BaseCRUD
from src.app.models.seo import PerformanceMetrics
from src.app.models.tracked_page import TrackedPage
from src.app.schemas.metrics import (
    PerformanceMetricsCreate,
    PerformanceMetricsUpdate,
)


class PerformanceMetricsCRUD(BaseCRUD[PerformanceMetrics, PerformanceMetricsCreate, PerformanceMetricsUpdate]):
    """CRUD operations for PerformanceMetrics model."""

    async def create_with_owner(
        self, db: AsyncSession, *, obj_in: PerformanceMetricsCreate, owner_id: int
    ) -> PerformanceMetrics:
        """Create new performance metrics with owner."""
        # Check if tracked page exists
        tracked_page = await db.get(TrackedPage, obj_in.tracked_page_id)
        if not tracked_page:
            raise HTTPException(status_code=404, detail="Tracked page not found")

        obj_in_data = obj_in.model_dump()
        db_obj = self.model(**obj_in_data, created_by_id=owner_id)
        db.add(db_obj)
        await db.commit()
        await db.refresh(db_obj)
        return db_obj

    async def get_by_tracked_page(
        self, db: AsyncSession, *, tracked_page_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[PerformanceMetrics]:
        """Get metrics by tracked page ID."""
        query = select(self.model).filter(self.model.tracked_page_id == tracked_page_id).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    async def get_latest_by_tracked_page(self, db: AsyncSession, *, tracked_page_id: int) -> PerformanceMetrics | None:
        """Get latest metrics by tracked page ID."""
        query = (
            select(self.model)
            .filter(self.model.tracked_page_id == tracked_page_id)
            .order_by(self.model.date.desc())
            .limit(1)
        )
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_timeframe(
        self, db: AsyncSession, *, tracked_page_id: int, start_date: datetime, end_date: datetime
    ) -> Sequence[PerformanceMetrics]:
        """Get metrics within a timeframe (monthly `date` column)."""
        # normalize to month starts
        start_month = start_date.replace(
            day=1, hour=0, minute=0, second=0, microsecond=0
        )

        end_month = end_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        # first day of the next month (exclusive upper bound)
        if end_month.month == 12:
            end_month_next = end_month.replace(year=end_month.year + 1, month=1)
        else:
            end_month_next = end_month.replace(month=end_month.month + 1)

        query = (
            select(self.model)
            .where(
                self.model.tracked_page_id == tracked_page_id,
                self.model.date >= start_month,
                self.model.date < end_month_next,  # half-open interval
            )
            .order_by(self.model.date)
        )

        result = await db.execute(query)
        return result.scalars().all()

    async def get_aggregated_metrics(
        self,
        db: AsyncSession,
        *,
        tracked_page_id: int,
        timeframe: str = "1m",  # 1d, 1w, 1m, 3m, 6m, 1y
    ) -> dict[str, Any]:
        """Get aggregated metrics for a timeframe."""
        # Calculate date range based on timeframe
        # date field is not timezone
        end_date = datetime.now()
        start_date = self._get_start_date(end_date, timeframe)

        # Get metrics within timeframe
        metrics = await self.get_by_timeframe(
            db,
            tracked_page_id=tracked_page_id,
            start_date=start_date,
            end_date=end_date,
        )

        if not metrics:
            return {
                "timeframe": timeframe,
                "aggregated_metrics": {},
                "trends": {},
                "insights": None,
            }

        # Calculate aggregated metrics
        aggregated = self._aggregate_metrics([m.metrics for m in metrics])
        trends = self._calculate_trends(metrics)
        insights = self._generate_insights(aggregated, trends)

        return {
            "timeframe": timeframe,
            "aggregated_metrics": aggregated,
            "trends": trends,
            "insights": insights,
        }

    async def compare_timeframes(
        self,
        db: AsyncSession,
        *,
        tracked_page_id: int,
        base_start: datetime,
        base_end: datetime,
        compare_start: datetime,
        compare_end: datetime,
    ) -> dict[str, Any]:
        """Compare metrics between two timeframes."""
        # Get metrics for both timeframes
        base_metrics = await self.get_by_timeframe(
            db,
            tracked_page_id=tracked_page_id,
            start_date=base_start,
            end_date=base_end,
        )
        compare_metrics = await self.get_by_timeframe(
            db,
            tracked_page_id=tracked_page_id,
            start_date=compare_start,
            end_date=compare_end,
        )

        # Calculate aggregated metrics for both periods
        base_agg = self._aggregate_metrics([m.metrics for m in base_metrics])
        compare_agg = self._aggregate_metrics([m.metrics for m in compare_metrics])

        # Calculate differences and percentage changes
        metrics_diff = {}
        percentage_changes = {}
        significant_changes = []

        for metric in base_agg:
            if metric in compare_agg:
                diff = base_agg[metric] - compare_agg[metric]
                metrics_diff[metric] = diff

                if compare_agg[metric] != 0:
                    pct_change = (diff / compare_agg[metric]) * 100
                    percentage_changes[metric] = pct_change

                    # Check if change is significant (e.g., > 10%)
                    if abs(pct_change) > 10:
                        significant_changes.append(
                            {
                                "metric": metric,
                                "change": pct_change,
                                "significance": "high" if abs(pct_change) > 20 else "medium",
                            }
                        )

        return {
            "base_timeframe": {
                "start": base_start,
                "end": base_end,
            },
            "compare_timeframe": {
                "start": compare_start,
                "end": compare_end,
            },
            "metrics_diff": metrics_diff,
            "percentage_changes": percentage_changes,
            "significant_changes": significant_changes,
        }

    def _get_start_date(self, end_date: datetime, timeframe: str) -> datetime:
        """Calculate start date based on timeframe."""
        timeframe_map: dict[str, timedelta] = {
            "1d": timedelta(days=1),
            "1w": timedelta(weeks=1),
            "1m": timedelta(days=30),
            "3m": timedelta(days=90),
            "6m": timedelta(days=180),
            "1y": timedelta(days=365),
        }
        delta: timedelta = timeframe_map.get(timeframe) or timeframe_map["1m"]

        return end_date - delta

    def _aggregate_metrics(self, metrics_list: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Aggregate metrics from multiple records."""
        if not metrics_list:
            return {}

        aggregated = {}
        for metric in metrics_list[0].keys():
            values = [m[metric] for m in metrics_list if metric in m]
            if values:
                aggregated[metric] = sum(values) / len(values)

        return aggregated

    def _calculate_trends(self, metrics: Sequence[PerformanceMetrics]) -> dict[str, Any]:
        """Calculate trends from metrics."""
        if not metrics:
            return {}

        trends = {}
        sorted_metrics = sorted(metrics, key=lambda x: x.date)

        # Calculate trends for each metric
        for metric in sorted_metrics[0].metrics.keys():
            values = [m.metrics[metric] for m in sorted_metrics if metric in m.metrics]
            if len(values) >= 2:
                trend = (values[-1] - values[0]) / len(values)
                trends[metric] = {
                    "direction": "up" if trend > 0 else "down",
                    "change_rate": abs(trend),
                }

        return trends

    def _generate_insights(self, aggregated: Mapping[str, Any], trends: Mapping[str, Any]) -> str | None:
        """Generate insights from aggregated metrics and trends."""
        insights = []

        # Add insights based on metrics and trends
        for metric, value in aggregated.items():
            if metric in trends:
                trend = trends[metric]
                if trend["direction"] == "up" and trend["change_rate"] > 0.1:
                    insights.append(f"{metric} is showing strong positive growth")
                elif trend["direction"] == "down" and trend["change_rate"] > 0.1:
                    insights.append(f"{metric} is showing significant decline")

        return "; ".join(insights) if insights else None


crud_metrics = PerformanceMetricsCRUD(PerformanceMetrics)
