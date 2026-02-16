"""SERP-related test fixtures.

This module provides fixtures for SerpQuery, SerpEntry, and CompetitorPage models.
"""

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.seo import Brief, BriefKeyword, Keyword
from src.app.models.serp import CompetitorPage, CompetitorSnapshot, SerpEntry, SerpQuery
from tests.factories.seo import BriefKeywordFactory, KeywordFactory
from tests.factories.serp import (
    CompetitorPageFactory,
    CompetitorSnapshotFactory,
    SerpEntryFactory,
    SerpQueryFactory,
)


@pytest_asyncio.fixture
async def test_serp_query(db_session: AsyncSession, test_brief: Brief) -> SerpQuery:
    """Create a basic SerpQuery linked to test_brief.

    Returns a SerpQuery instance with default query parameters.
    """
    serp_query: SerpQuery = SerpQueryFactory.build(
        document=test_brief,
        query="test search query",
        location="Germany",
        language="de",
        device="desktop",
    )
    db_session.add(serp_query)
    await db_session.commit()
    await db_session.refresh(serp_query)
    return serp_query


@pytest_asyncio.fixture
async def test_serp_query_with_entries(
    db_session: AsyncSession, test_brief: Brief
) -> SerpQuery:
    """Create a SerpQuery with multiple SerpEntry records.

    Returns a SerpQuery with 10 SerpEntry records at ranks 1-10.
    """
    serp_query: SerpQuery = SerpQueryFactory.build(
        document=test_brief,
        query="seo optimization",
        location="Germany",
        language="de",
        device="desktop",
    )
    db_session.add(serp_query)
    await db_session.commit()
    await db_session.refresh(serp_query)

    # Create 10 SERP entries
    for i in range(1, 11):
        competitor_page = CompetitorPageFactory.build(
            url=f"https://example{i}.com/page",
            domain=f"example{i}.com",
        )
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        entry = SerpEntryFactory.build(
            serp_query=serp_query,
            competitor_page=competitor_page,
            rank=i,
            url=f"https://example{i}.com/page",
            domain=f"example{i}.com",
            title=f"Result {i} Title",
            snippet=f"This is the snippet for result {i}.",
        )
        db_session.add(entry)

    await db_session.commit()
    await db_session.refresh(serp_query)
    return serp_query


@pytest_asyncio.fixture
async def test_serp_entries(
    db_session: AsyncSession, test_serp_query: SerpQuery
) -> list[SerpEntry]:
    """Create multiple SerpEntry records for a query.

    Returns a list of 5 SerpEntry instances.
    """
    entries: list[SerpEntry] = []

    for i in range(1, 6):
        competitor_page = CompetitorPageFactory.build(
            url=f"https://competitor{i}.example.com/page",
            domain=f"competitor{i}.example.com",
        )
        db_session.add(competitor_page)
        await db_session.commit()
        await db_session.refresh(competitor_page)

        entry: SerpEntry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            competitor_page=competitor_page,
            rank=i,
            url=f"https://competitor{i}.example.com/page",
            domain=f"competitor{i}.example.com",
        )
        db_session.add(entry)
        entries.append(entry)

    await db_session.commit()
    for entry in entries:
        await db_session.refresh(entry)

    return entries


@pytest_asyncio.fixture
async def test_competitor_page(db_session: AsyncSession) -> CompetitorPage:
    """Create a CompetitorPage.

    Returns a CompetitorPage instance.
    """
    competitor_page: CompetitorPage = CompetitorPageFactory.build(
        url="https://test-competitor.example.com/page",
        domain="test-competitor.example.com",
    )
    db_session.add(competitor_page)
    await db_session.commit()
    await db_session.refresh(competitor_page)
    return competitor_page


@pytest_asyncio.fixture
async def test_brief_with_primary_keyword_and_serp(
    db_session: AsyncSession, test_brief: Brief
) -> tuple[Brief, BriefKeyword, Keyword, SerpQuery]:
    """Create brief with primary BriefKeyword and associated SerpQuery.

    Returns a tuple of (brief, brief_keyword, keyword, serp_query). This is useful for testing get_by_keyword methods.
    """
    # Create keyword
    keyword: Keyword = KeywordFactory.build(keyword_text="primary test keyword")
    db_session.add(keyword)
    await db_session.commit()
    await db_session.refresh(keyword)

    # Create primary BriefKeyword
    brief_keyword: BriefKeyword = BriefKeywordFactory.build(
        document=test_brief,
        keyword=keyword,
        is_primary=True,
    )
    db_session.add(brief_keyword)
    await db_session.commit()
    await db_session.refresh(brief_keyword)

    # Create SerpQuery for this brief
    serp_query: SerpQuery = SerpQueryFactory.build(
        document=test_brief,
        query="primary test keyword",
        location="Germany",
        language="de",
        device="desktop",
    )
    db_session.add(serp_query)
    await db_session.commit()
    await db_session.refresh(serp_query)

    return test_brief, brief_keyword, keyword, serp_query


@pytest_asyncio.fixture
async def test_competitor_snapshot(
    db_session: AsyncSession, test_competitor_page: CompetitorPage
) -> CompetitorSnapshot:
    """Create a completed CompetitorSnapshot for age testing.

    Returns a CompetitorSnapshot with 'completed' status linked to test_competitor_page.
    """
    snapshot: CompetitorSnapshot = CompetitorSnapshotFactory.build(
        competitor_page=test_competitor_page,
        status="completed",
    )
    db_session.add(snapshot)
    await db_session.commit()
    await db_session.refresh(snapshot)
    return snapshot
