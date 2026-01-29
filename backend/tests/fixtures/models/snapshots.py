"""Snapshot-related test fixtures.

This module provides fixtures for PageSnapshot and SnapshotHeading models.
"""

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.models.seo import PageSnapshot, SnapshotHeading
from src.app.models.tracked_page import TrackedPage
from tests.factories.seo import PageSnapshotFactory, SnapshotHeadingFactory


@pytest_asyncio.fixture
async def test_snapshot(
    db_session: AsyncSession, test_tracked_page: TrackedPage
) -> PageSnapshot:
    """Create a test PageSnapshot linked to a tracked page.

    Returns a PageSnapshot instance with default page_metadata.
    """
    snapshot: PageSnapshot = PageSnapshotFactory.build(
        tracked_page=test_tracked_page,
        url=test_tracked_page.main_url,
    )
    db_session.add(snapshot)
    await db_session.commit()
    await db_session.refresh(snapshot)
    return snapshot


@pytest_asyncio.fixture
async def test_snapshot_standalone(db_session: AsyncSession) -> PageSnapshot:
    """Create a test PageSnapshot without tracked_page.

    Returns a PageSnapshot instance not linked to any TrackedPage.
    """
    snapshot: PageSnapshot = PageSnapshotFactory.build(
        tracked_page=None,
        tracked_page_id=None,
    )
    db_session.add(snapshot)
    await db_session.commit()
    await db_session.refresh(snapshot)
    return snapshot


@pytest_asyncio.fixture
async def test_snapshot_with_headings(
    db_session: AsyncSession, test_tracked_page: TrackedPage
) -> PageSnapshot:
    """Create a PageSnapshot with 5 SnapshotHeading items.

    Returns a PageSnapshot with headings at positions 0-4, various levels (h1-h3).
    """
    snapshot: PageSnapshot = PageSnapshotFactory.build(
        tracked_page=test_tracked_page,
    )
    db_session.add(snapshot)
    await db_session.commit()
    await db_session.refresh(snapshot)

    # Create headings with varying levels
    heading_data = [
        {"level": 1, "text": "Main Title", "position": 0},
        {"level": 2, "text": "Section One", "position": 1},
        {"level": 3, "text": "Subsection 1.1", "position": 2},
        {"level": 2, "text": "Section Two", "position": 3},
        {"level": 3, "text": "Subsection 2.1", "position": 4},
    ]

    for data in heading_data:
        heading = SnapshotHeadingFactory.build(
            snapshot=snapshot,
            level=data["level"],
            text=data["text"],
            position=data["position"],
        )
        db_session.add(heading)

    await db_session.commit()

    # Reload with headings
    stmt = (
        select(PageSnapshot)
        .options(selectinload(PageSnapshot.headings))
        .where(PageSnapshot.id == snapshot.id)
    )
    return (await db_session.execute(stmt)).scalar_one()


@pytest_asyncio.fixture
async def test_snapshot_pair(
    db_session: AsyncSession, test_tracked_page: TrackedPage
) -> tuple[PageSnapshot, PageSnapshot]:
    """Create two snapshots for comparison testing.

    Returns a tuple of (base_snapshot, compare_snapshot) with different metadata.
    """
    base_snapshot: PageSnapshot = PageSnapshotFactory.build(
        tracked_page=test_tracked_page,
        url=test_tracked_page.main_url,
        page_metadata={
            "title": "Original Title",
            "description": "Original description",
            "canonical": "https://example.com/original",
        },
    )
    db_session.add(base_snapshot)

    compare_snapshot: PageSnapshot = PageSnapshotFactory.build(
        tracked_page=test_tracked_page,
        url=test_tracked_page.main_url,
        page_metadata={
            "title": "Updated Title",
            "description": "Original description",  # Same
            "robots": "noindex",  # New key
            # canonical removed
        },
    )
    db_session.add(compare_snapshot)

    await db_session.commit()
    await db_session.refresh(base_snapshot)
    await db_session.refresh(compare_snapshot)

    return base_snapshot, compare_snapshot


@pytest_asyncio.fixture
async def test_heading(
    db_session: AsyncSession, test_snapshot: PageSnapshot
) -> SnapshotHeading:
    """Create a single test SnapshotHeading.

    Returns a SnapshotHeading linked to test_snapshot.
    """
    heading: SnapshotHeading = SnapshotHeadingFactory.build(
        snapshot=test_snapshot,
        level=2,
        text="Test Heading",
        position=0,
    )
    db_session.add(heading)
    await db_session.commit()
    await db_session.refresh(heading)
    return heading
