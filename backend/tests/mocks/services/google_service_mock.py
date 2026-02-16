"""Mock GoogleService with realistic Search Console data responses.

This module provides a mock implementation of GoogleService that returns realistic Search Console performance data for
testing without making actual API calls.
"""

import random
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import MagicMock


class MockGoogleService:
    """Mock implementation of GoogleService with realistic Search Console data.

    This mock provides realistic performance metrics (clicks, impressions, CTR, position)
    similar to what Google Search Console would return.

    Usage:
        mock_service = MockGoogleService()
        data = await mock_service.get_performance_data(
            site_url="https://example.com",
            start_date="2024-01-01",
            end_date="2024-01-31"
        )
    """

    # Sample queries with realistic metrics
    SAMPLE_QUERIES: list[dict[str, Any]] = [
        {
            "query": "insurance quotes",
            "clicks": 1250,
            "impressions": 45000,
            "ctr": 2.78,
            "position": 8.5,
        },
        {
            "query": "best insurance",
            "clicks": 980,
            "impressions": 38000,
            "ctr": 2.58,
            "position": 12.3,
        },
        {
            "query": "cheap insurance",
            "clicks": 850,
            "impressions": 52000,
            "ctr": 1.63,
            "position": 15.7,
        },
        {
            "query": "insurance comparison",
            "clicks": 720,
            "impressions": 28000,
            "ctr": 2.57,
            "position": 9.2,
        },
        {
            "query": "insurance rates",
            "clicks": 650,
            "impressions": 31000,
            "ctr": 2.10,
            "position": 11.4,
        },
        {
            "query": "online insurance",
            "clicks": 540,
            "impressions": 24000,
            "ctr": 2.25,
            "position": 10.8,
        },
        {
            "query": "insurance near me",
            "clicks": 480,
            "impressions": 19000,
            "ctr": 2.53,
            "position": 7.6,
        },
        {
            "query": "get insurance quote",
            "clicks": 420,
            "impressions": 15000,
            "ctr": 2.80,
            "position": 6.9,
        },
        {
            "query": "insurance policy",
            "clicks": 380,
            "impressions": 22000,
            "ctr": 1.73,
            "position": 14.2,
        },
        {
            "query": "insurance coverage",
            "clicks": 320,
            "impressions": 18000,
            "ctr": 1.78,
            "position": 13.5,
        },
    ]

    # Sample pages
    SAMPLE_PAGES = [
        "/insurance-guide",
        "/insurance-quotes",
        "/compare-insurance",
        "/insurance-rates",
        "/best-insurance-companies",
        "/insurance-faq",
        "/insurance-tips",
    ]

    def __init__(self, worker_ctx: dict | None = None):
        """Initialize mock Google service.

        Args:
            worker_ctx: Optional worker context (for API compatibility)
        """
        self.worker_ctx = worker_ctx
        self.client = MagicMock()

    async def get_search_console_service(self) -> "MockSearchConsoleService":
        """Return mock Search Console service."""
        return MockSearchConsoleService()

    async def get_performance_data(
        self,
        site_url: str,
        start_date: str,
        end_date: str,
        dimensions: list[str] | None = None,
        row_limit: int = 1000,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock Search Console performance data.

        Args:
            site_url: The site URL to get data for
            start_date: Start date (YYYY-MM-DD format)
            end_date: End date (YYYY-MM-DD format)
            dimensions: Dimensions to include (query, page, country, device, date)
            row_limit: Maximum number of rows
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing performance rows with metrics
        """
        dimensions = dimensions or ["query"]
        rows = []

        # Generate data based on dimensions
        if "query" in dimensions:
            for query_data in self.SAMPLE_QUERIES[:row_limit]:
                row = {
                    "keys": [query_data["query"]],
                    "clicks": query_data["clicks"] + random.randint(-100, 100),
                    "impressions": query_data["impressions"] + random.randint(-500, 500),
                    "ctr": query_data["ctr"] + random.uniform(-0.5, 0.5),
                    "position": query_data["position"] + random.uniform(-2, 2),
                }
                rows.append(row)

        if "page" in dimensions:
            for page in self.SAMPLE_PAGES[:row_limit]:
                row = {
                    "keys": [f"{site_url}{page}"],
                    "clicks": random.randint(100, 2000),
                    "impressions": random.randint(5000, 50000),
                    "ctr": round(random.uniform(1.0, 5.0), 2),
                    "position": round(random.uniform(5.0, 20.0), 1),
                }
                rows.append(row)

        if "date" in dimensions:
            # Generate daily data
            start = datetime.strptime(start_date, "%Y-%m-%d")
            end = datetime.strptime(end_date, "%Y-%m-%d")
            current = start

            while current <= end and len(rows) < row_limit:
                row = {
                    "keys": [current.strftime("%Y-%m-%d")],
                    "clicks": random.randint(50, 500),
                    "impressions": random.randint(2000, 20000),
                    "ctr": round(random.uniform(1.5, 4.0), 2),
                    "position": round(random.uniform(8.0, 15.0), 1),
                }
                rows.append(row)
                current += timedelta(days=1)

        return {
            "rows": rows[:row_limit],
            "responseAggregationType": "byPage" if "page" in dimensions else "byProperty",
        }

    async def get_page_performance(
        self,
        site_url: str,
        page_url: str,
        start_date: str,
        end_date: str,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock performance data for a specific page.

        Args:
            site_url: The site URL
            page_url: Specific page URL to get data for
            start_date: Start date (YYYY-MM-DD format)
            end_date: End date (YYYY-MM-DD format)
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing page performance metrics
        """
        return {
            "page": page_url,
            "clicks": random.randint(500, 5000),
            "impressions": random.randint(10000, 100000),
            "ctr": round(random.uniform(1.5, 5.0), 2),
            "position": round(random.uniform(5.0, 20.0), 1),
            "top_queries": [
                {"query": q["query"], "clicks": q["clicks"]}
                for q in random.sample(self.SAMPLE_QUERIES, min(5, len(self.SAMPLE_QUERIES)))
            ],
        }


class MockSearchConsoleService:
    """Mock Search Console API service."""

    def __init__(self):
        """Initialize mock Search Console service."""
        self.searchanalytics = MagicMock()

    def searchanalytics(self):
        """Return search analytics resource."""
        return MockSearchAnalytics()


class MockSearchAnalytics:
    """Mock Search Analytics API resource."""

    def query(self, siteUrl: str, body: dict) -> "MockQuery":
        """Create a query request."""
        return MockQuery(siteUrl, body)


class MockQuery:
    """Mock API query."""

    def __init__(self, site_url: str, body: dict):
        """Initialize mock query."""
        self.site_url = site_url
        self.body = body

    def execute(self) -> dict[str, Any]:
        """Execute the query and return mock results."""
        rows = []
        row_limit = self.body.get("rowLimit", 1000)

        for i in range(min(10, row_limit)):
            rows.append(
                {
                    "keys": [f"keyword_{i}"],
                    "clicks": random.randint(100, 1000),
                    "impressions": random.randint(5000, 50000),
                    "ctr": round(random.uniform(1.0, 5.0), 4),
                    "position": round(random.uniform(5.0, 20.0), 1),
                }
            )

        return {
            "rows": rows,
            "responseAggregationType": "byProperty",
        }


# Export for convenience
__all__ = ["MockGoogleService", "MockSearchConsoleService"]
