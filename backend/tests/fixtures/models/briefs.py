"""Brief-related test fixtures.

This module provides fixtures for Brief models and related entities.
"""

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.models.seo import Brief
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


@pytest_asyncio.fixture
async def test_brief(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Brief:
    """Create a test Brief.

    Returns a Brief instance with basic configuration.
    """
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(brief)
    await db_session.commit()
    await db_session.refresh(brief)
    return brief


@pytest_asyncio.fixture
async def test_brief_with_keywords(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Brief:
    """Create a test Brief with associated keywords.

    Returns a Brief with 5 associated BriefKeywords.
    """
    # Create the brief
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(brief)
    await db_session.commit()
    await db_session.refresh(brief)

    # Create keywords and associate them with the brief
    for i in range(5):
        keyword = KeywordFactory.build(keyword_text=f"keyword_{i}")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
        )
        db_session.add(brief_keyword)

    await db_session.commit()
    await db_session.refresh(brief)
    return brief


@pytest_asyncio.fixture
async def test_brief_with_competitors(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Brief:
    """Create a test Brief with associated competitors.

    Returns a Brief with 3 associated competitors.
    """
    # Create the brief
    brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(brief)
    await db_session.commit()

    # Create competitor pages and associate them with the brief
    for i in range(3):
        competitor_page = CompetitorPageFactory.build(
            url=f"https://competitor{i}.example.com/page",
            domain=f"competitor{i}.example.com",
        )

        brief_competitor = BriefCompetitorFactory.build(
            document=brief,
            competitor_page=competitor_page,
            is_primary=(i == 0),  # First competitor is primary
        )
        db_session.add(brief_competitor)

    await db_session.commit()
    stmt = (
        select(Brief)
        .where(Brief.id == brief.id)
        .options(
            selectinload(Brief.competitors).selectinload(
                BriefCompetitor.competitor_page
            )
        )
    )
    brief = await db_session.execute(stmt)
    db_brief: Brief | None = brief.scalars().first()
    assert db_brief is not None
    return db_brief


@pytest_asyncio.fixture
async def test_brief_full(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Brief:
    """Create a fully populated test Brief.

    Returns a Brief with keywords, competitors, and sections.
    """
    # Create the brief
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(brief)
    await db_session.commit()
    await db_session.refresh(brief)

    # Create keywords
    for i in range(5):
        keyword = KeywordFactory.build(keyword_text=f"full_keyword_{i}")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=(i == 0),
        )
        db_session.add(brief_keyword)

    # Create competitors
    for i in range(3):
        competitor_page = CompetitorPageFactory.build(
            url=f"https://full-competitor{i}.example.com/page",
            domain=f"full-competitor{i}.example.com",
        )
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        brief_competitor = BriefCompetitorFactory.build(
            document=brief,
            competitor_page=competitor_page,
            is_primary=(i == 0),
        )
        db_session.add(brief_competitor)

    # Create sections
    section_names = [
        "overview",
        "performance",
        "keywords",
        "competitors",
        "recommendations",
    ]
    for name in section_names:
        section = BriefSectionFactory.build(
            document=brief,
            name=name,
        )
        db_session.add(section)

    await db_session.commit()
    await db_session.refresh(brief)
    return brief
