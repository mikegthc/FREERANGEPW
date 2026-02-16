"""Fixtures for keyword analysis tests.

This module provides fixtures for testing get_keyword_analysis_base.
"""

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.models.seo import Brief, KeywordAnalysis
from src.app.models.serp import BriefCompetitor
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import (
    BriefCompetitorFactory,
    BriefFactory,
    BriefKeywordFactory,
    BriefSectionFactory,
    CompetitorPageFactory,
    KeywordFactory,
)
from tests.factories.seo import (
    KeywordAnalysisFactory,
    PageSnapshotFactory,
    PlacementFactory,
    SnapshotHeadingFactory,
)
from tests.factories.tracked_page import TrackedPageFactory


@pytest_asyncio.fixture
async def test_brief_with_analysis_metadata(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> Brief:
    """Create a test Brief with analysis_metadata set."""
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(brief)
    await db_session.commit()
    await db_session.refresh(brief)
    return brief


@pytest_asyncio.fixture
async def test_brief_with_keyword_analysis_section(
    db_session: AsyncSession, test_brief_with_analysis_metadata: Brief
) -> Brief:
    """Create a test Brief with keyword_analysis section."""
    section = BriefSectionFactory.build(
        document=test_brief_with_analysis_metadata,
        name="keyword_analysis",
        content="Custom keyword analysis section text",
        display=True,
    )
    db_session.add(section)
    await db_session.commit()
    return test_brief_with_analysis_metadata


@pytest_asyncio.fixture
async def test_brief_with_section_display_false(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> Brief:
    """Create a test Brief with keyword_analysis section where display=False."""
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(brief)
    await db_session.commit()

    section = BriefSectionFactory.build(
        document=brief,
        name="keyword_analysis",
        content="Hidden section content",
        display=False,
    )
    db_session.add(section)
    await db_session.commit()
    await db_session.refresh(brief)
    return brief


@pytest_asyncio.fixture
async def test_brief_with_tracked_page(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> Brief:
    """Create a test Brief with a tracked page."""
    brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(brief)
    await db_session.commit()

    tracked_page = TrackedPageFactory.build(
        tenant=test_tenant,
        document=brief,
        main_url="https://www.example.com/test-page",
    )
    db_session.add(tracked_page)
    await db_session.commit()

    # Reload brief with tracked_pages relationship
    stmt = (
        select(Brief)
        .where(Brief.id == brief.id)
        .options(selectinload(Brief.tracked_pages))
    )
    result = await db_session.execute(stmt)
    db_brief = result.scalars().first()
    assert db_brief is not None
    return db_brief


@pytest_asyncio.fixture
async def test_brief_with_tracked_page_and_snapshot(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> Brief:
    """Create a test Brief with tracked page, snapshot, headings, and placements."""
    brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(brief)
    await db_session.commit()

    tracked_page = TrackedPageFactory.build(
        tenant=test_tenant,
        document=brief,
        main_url="https://www.example.com/test-page",
    )
    db_session.add(tracked_page)
    await db_session.commit()

    snapshot = PageSnapshotFactory.build(
        tracked_page=tracked_page,
        url="https://www.example.com/test-page",
    )
    db_session.add(snapshot)
    await db_session.commit()

    # Create headings
    heading1 = SnapshotHeadingFactory.build(
        snapshot=snapshot,
        level=1,
        text="Main Heading",
        position=0,
    )
    heading2 = SnapshotHeadingFactory.build(
        snapshot=snapshot,
        level=2,
        text="Subheading",
        position=1,
    )
    db_session.add_all([heading1, heading2])
    await db_session.commit()

    # Create keywords and brief keywords
    keyword1 = KeywordFactory.build(keyword_text="primary keyword", volume=1000)
    keyword2 = KeywordFactory.build(keyword_text="secondary keyword", volume=500)
    db_session.add_all([keyword1, keyword2])
    await db_session.commit()

    brief_keyword1 = BriefKeywordFactory.build(
        document=brief,
        keyword=keyword1,
        is_primary=True,
    )
    brief_keyword2 = BriefKeywordFactory.build(
        document=brief,
        keyword=keyword2,
        is_primary=False,
    )
    db_session.add_all([brief_keyword1, brief_keyword2])
    await db_session.commit()

    # Create placements (use 'heading' not 'snapshot_heading' for relationship)
    placement1 = PlacementFactory.build(
        brief_keyword=brief_keyword1,
        heading=heading1,
        tracked_page=tracked_page,
        keyword=keyword1,
        manual=False,
        position=0,
    )
    placement2 = PlacementFactory.build(
        brief_keyword=brief_keyword2,
        heading=heading2,
        tracked_page=tracked_page,
        keyword=keyword2,
        manual=True,
        position=1,
    )
    db_session.add_all([placement1, placement2])
    await db_session.commit()

    # Reload brief with all relationships
    stmt = (
        select(Brief)
        .where(Brief.id == brief.id)
        .options(selectinload(Brief.tracked_pages))
    )
    result = await db_session.execute(stmt)
    db_brief = result.scalars().first()
    assert db_brief is not None
    return db_brief


@pytest_asyncio.fixture
async def test_brief_with_primary_competitors(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> Brief:
    """Create a test Brief with 10 primary competitors for truncation tests."""
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(brief)
    await db_session.commit()

    # Create 10 primary competitors with positions 1-10
    for i in range(1, 11):
        competitor_page = CompetitorPageFactory.build(
            url=f"https://competitor{i}.example.com/page",
            domain=f"competitor{i}.example.com",
            page_metadata={"position": i},
        )
        brief_competitor = BriefCompetitorFactory.build(
            document=brief,
            competitor_page=competitor_page,
            is_primary=True,
        )
        db_session.add(brief_competitor)

    await db_session.commit()

    # Reload with competitors
    stmt = (
        select(Brief)
        .where(Brief.id == brief.id)
        .options(
            selectinload(Brief.competitors).selectinload(
                BriefCompetitor.competitor_page
            )
        )
    )
    result = await db_session.execute(stmt)
    db_brief = result.scalars().first()
    assert db_brief is not None
    return db_brief


@pytest_asyncio.fixture
async def test_keyword_analysis_with_metadata(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> KeywordAnalysis:
    """Create a test KeywordAnalysis with analysis_metadata set.

    KeywordAnalysis does not implement HasUrl protocol, so it exercises the non-HasUrl code path.
    """
    keyword_analysis: KeywordAnalysis = KeywordAnalysisFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        analysis_metadata={"tracked_page_rank": 5},
        focus_keyword="test keyword",
    )
    db_session.add(keyword_analysis)
    await db_session.commit()
    await db_session.refresh(keyword_analysis)
    return keyword_analysis
