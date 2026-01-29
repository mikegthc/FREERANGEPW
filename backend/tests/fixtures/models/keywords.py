"""Keyword-related test fixtures.

This module provides fixtures for Keyword and BriefKeyword models.
"""

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.seo import Brief, BriefKeyword, Keyword
from tests.factories import BriefKeywordFactory, KeywordFactory


@pytest_asyncio.fixture
async def test_keyword(db_session: AsyncSession) -> Keyword:
    """Create a test Keyword.

    Returns a Keyword instance with realistic SEO metrics.
    """
    keyword: Keyword = KeywordFactory.build()
    db_session.add(keyword)
    await db_session.commit()
    await db_session.refresh(keyword)
    return keyword


@pytest_asyncio.fixture
async def test_keywords(db_session: AsyncSession) -> list[Keyword]:
    """Create multiple test Keywords.

    Returns a list of 10 Keyword instances.
    """
    keywords = []
    for i in range(10):
        keyword = KeywordFactory.build(keyword_text=f"test_keyword_{i}")
        db_session.add(keyword)
        keywords.append(keyword)

    await db_session.commit()
    for keyword in keywords:
        await db_session.refresh(keyword)

    return keywords


@pytest_asyncio.fixture
async def test_brief_keyword(
    db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
) -> BriefKeyword:
    """Create a test BriefKeyword.

    Returns a BriefKeyword linking test_brief to test_keyword.
    """
    brief_keyword: BriefKeyword = BriefKeywordFactory.build(
        document=test_brief,
        keyword=test_keyword,
    )
    db_session.add(brief_keyword)
    await db_session.commit()
    await db_session.refresh(brief_keyword)
    return brief_keyword


@pytest_asyncio.fixture
async def test_focus_keyword(
    db_session: AsyncSession, test_brief: Brief
) -> BriefKeyword:
    """Create a focus keyword for a Brief.

    Returns a BriefKeyword marked as the primary/focus keyword.
    """
    keyword = KeywordFactory.build(keyword_text="focus keyword")
    db_session.add(keyword)
    await db_session.commit()
    await db_session.refresh(keyword)

    brief_keyword: BriefKeyword = BriefKeywordFactory.build(
        document=test_brief,
        keyword=keyword,
        is_primary=True,
    )
    db_session.add(brief_keyword)
    await db_session.commit()
    await db_session.refresh(brief_keyword)
    return brief_keyword


@pytest_asyncio.fixture
async def test_brief_with_multiple_keywords(
    db_session: AsyncSession, test_brief: Brief
) -> tuple[Brief, list[BriefKeyword]]:
    """Create a Brief with multiple BriefKeywords including primary and suggested.

    Returns a tuple of (brief, list of BriefKeywords).
    """
    keywords_data = []

    # Primary keyword
    primary_keyword = KeywordFactory.build(keyword_text="primary keyword")
    db_session.add(primary_keyword)
    await db_session.commit()
    await db_session.refresh(primary_keyword)

    primary_bk = BriefKeywordFactory.build(
        document=test_brief,
        keyword=primary_keyword,
        is_primary=True,
        intent="0",
        score=85.0,
    )
    db_session.add(primary_bk)
    keywords_data.append(primary_bk)

    # Suggested keywords
    for i in range(3):
        kw = KeywordFactory.build(keyword_text=f"suggested_keyword_{i}")
        db_session.add(kw)
        await db_session.commit()
        await db_session.refresh(kw)

        bk = BriefKeywordFactory.build(
            document=test_brief,
            keyword=kw,
            suggested=True,
            is_primary=False,
            score=70.0 - (i * 10),
        )
        db_session.add(bk)
        keywords_data.append(bk)

    # Regular keywords
    for i in range(2):
        kw = KeywordFactory.build(keyword_text=f"regular_keyword_{i}")
        db_session.add(kw)
        await db_session.commit()
        await db_session.refresh(kw)

        bk = BriefKeywordFactory.build(
            document=test_brief,
            keyword=kw,
            suggested=False,
            is_primary=False,
            score=50.0 - (i * 10),
        )
        db_session.add(bk)
        keywords_data.append(bk)

    await db_session.commit()
    for bk in keywords_data:
        await db_session.refresh(bk)

    return test_brief, keywords_data


@pytest_asyncio.fixture
async def brief_keyword_with_competitor_usage(
    db_session: AsyncSession, test_brief: Brief
) -> BriefKeyword:
    """Create a BriefKeyword with competitor_usage data for gap testing.

    Returns a BriefKeyword with competitor_usage showing a gap (domestic_usage=0 but competitors have usage).
    """
    keyword = KeywordFactory.build(keyword_text="gap keyword")
    db_session.add(keyword)
    await db_session.commit()
    await db_session.refresh(keyword)

    brief_keyword: BriefKeyword = BriefKeywordFactory.build(
        document=test_brief,
        keyword=keyword,
        competitor_usage={
            "competitor_usage": [1, 1, 0, 1, 0],
            "domestic_usage": 0,
        },
        intent="0123",
    )
    db_session.add(brief_keyword)
    await db_session.commit()
    await db_session.refresh(brief_keyword)
    return brief_keyword
