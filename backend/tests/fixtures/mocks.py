"""Mock fixtures for testing.

This module provides fixtures for mocking common patterns used in tests.
"""

from contextlib import asynccontextmanager
from unittest.mock import MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.fixture
def mock_optimized_transaction(db_session: AsyncSession):
    """Mock optimized_transaction_pattern that uses begin_nested() instead of begin().

    This fixture is needed because the test db_session already has an active transaction
    (nested savepoint), so calling session.begin() directly fails. This mock redirects
    begin() calls to begin_nested() for compatibility with the test transaction setup.

    Usage:
        with patch(
            "src.app.core.worker.tasks.insights_tasks.data_fetching.optimized_transaction_pattern",
            mock_optimized_transaction,
        ):
            result = await some_function_using_optimized_transaction()
    """

    @asynccontextmanager
    async def mock_optimized_transaction_impl():
        original_begin = db_session.begin

        @asynccontextmanager
        async def mock_begin():
            async with db_session.begin_nested():
                yield

        db_session.begin = mock_begin
        try:
            yield db_session
        finally:
            db_session.begin = original_begin

    return mock_optimized_transaction_impl


@pytest.fixture
def mock_tracked_pages() -> list[MagicMock]:
    """Create mock TrackedPage objects for testing."""
    pages = []
    for i in range(3):
        page = MagicMock()
        page.id = i + 1
        pages.append(page)
    return pages


@pytest.fixture
def mock_competitors() -> list[MagicMock]:
    """Create mock BriefCompetitor objects for testing."""
    competitors = []
    for i in range(3):
        competitor = MagicMock()
        competitor.id = i + 100
        competitors.append(competitor)
    return competitors


@pytest.fixture
def mock_performance_metrics() -> MagicMock:
    """Create mock PerformanceMetrics object for testing."""
    metrics = MagicMock()
    metrics.id = 999
    return metrics
