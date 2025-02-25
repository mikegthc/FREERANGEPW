import asyncio
import logging
from urllib.parse import urlparse
from datetime import datetime, UTC, timedelta
from typing import Optional, Dict, Any
import json
import httpx
from bs4 import BeautifulSoup

import pytest
import uvloop
from arq.worker import Worker, Retry
from arq.connections import RedisSettings, create_pool
from serpapi import GoogleSearch
from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import DateTime

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.models.seo import Brief, BriefSection, Keyword, BriefKeyword, TrackedPage, PageSnapshot, SnapshotHeading
from src.app.models.serp import (
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpQuery,
    SerpEntry,
    BriefCompetitor
)
from firecrawl import FirecrawlApp
from src.app.services.firecrawl import FirecrawlService
from src.app.services.ai_service import AIService, KeywordExtractionRequest, KeywordGenerationRequest, KeywordEmbeddingRequest, ContentAnalysisRequest
from src.app.services.serp_service import SerpService, SerpApiRequest, SerpApiKeywordRequest, SerpApiKeywordResponse
from src.app.services.semrush_service import SemrushService, SemrushKeywordRequest, SemrushKeywordResponse, SemrushKeywordDataRequest
from src.app.core.content_analyzer import ContentAnalyzer
from src.app.models.seo import Tenant
from src.app.models.user import User
from src.app.models.tenant_user import TenantUser
from src.app.models.enums import LanguageEnum, CountryEnum
from src.app.core.worker.functions import (
    score_keywords,
    analyze_page_snapshot
)

@pytest.fixture(scope="session")
async def test_user():
    async with async_session() as session:
        test_user = User(
                email="testtesttest@example.com",
                username="testtestestuser",
                name="Test User",
                hashed_password="whateverhash",
                first_name="Test",
                last_name="User",
                created_at=datetime.now(),
                updated_at=datetime.now()
            )
        session.add(test_user)
        await session.commit()
        await session.refresh(test_user)
        
        yield test_user
        
        # Hard delete the user and cascade to related records
        await session.delete(test_user)
        await session.commit()

@pytest.fixture(scope="session")
async def test_tenant():
    async with async_session() as session:
        # Create a test tenant
        test_tenant = Tenant(
            name="Test Tenant",
            description="A temporary tenant for testing",
            domain="test-domain.com"
        )
        

        session.add(test_tenant)
        await session.commit()
        await session.refresh(test_tenant)
        
        yield test_tenant
        
        # Cleanup: Mark the tenant as deleted
        await session.delete(test_tenant)
        await session.commit()

@pytest.fixture(scope="session")
async def test_brief(test_tenant, test_user):
    async with async_session() as session:
        # Create a test brief
        test_brief = Brief(
            title="Test Brief",
            focus_keyword="focus_keyword",
            country=CountryEnum.US,
            language=LanguageEnum.EN,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id
        )
        
        session.add(test_brief)
        await session.commit()
        await session.refresh(test_brief)
        
        yield test_brief
        
        # Cleanup: Mark the brief as deleted
        await session.delete(test_brief)
        await session.commit()

@pytest.fixture(scope="session")
async def test_brief_keyword(test_brief):
    async with async_session() as session:
        kw1 = Keyword(
            keyword_text="focus_keyword",
            language="en",
            volume=10,
            kd=10,
        )
        kw2 = Keyword(
            keyword_text="test keyword",
            language="en",
            volume=100,
            kd=10,
        )
        session.add_all([kw1, kw2])
        await session.commit()
        
        brief_kw1 = BriefKeyword(
            brief_id=test_brief.id,
            keyword_id=kw1.id,
            volume=100,
            kd=10,
            cosine_similarity=0.6,
            intent="1",
            is_primary=True
        )
        brief_kw2 = BriefKeyword(
            brief_id=test_brief.id,
            keyword_id=kw2.id,
            volume=1000,
            kd=10,
            cosine_similarity=0.5,
            intent="0",
        )
        session.add_all([brief_kw1, brief_kw2])
        await session.commit()
        yield
        
        # Cleanup
        await session.delete(brief_kw1)
        await session.delete(brief_kw2)
        await session.delete(kw1)
        await session.delete(kw2)
        await session.commit()

@pytest.fixture(scope="session")
async def test_snapshot():
    async with async_session() as session:
        snapshot = PageSnapshot(
            url="https://www.example.com",
            title="Example Title",
            content="Example content",
            content_hash="a"*64,
            raw_html="<html></html>",
            page_metadata={},
            scraped_at=datetime.now(),
        )
        session.add(snapshot)
        await session.commit()
        yield snapshot
        
        # Cleanup
        await session.delete(snapshot)
        await session.commit()

@pytest.mark.asyncio(scope="session")
async def test_score_keywords(test_brief, test_brief_keyword) -> None:
    async with async_session() as session:
        ctx = {}
        result = await score_keywords(ctx, test_brief.id)
        assert "Scored keywords" in result

        stmt = select(BriefKeyword.score).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        scores = result.scalars().all()
        assert len(scores) == 2
        assert all(scores)
        print(scores)

@pytest.mark.asyncio(scope="session")
async def test_analyze_page_snapshot(test_snapshot) -> None:
    ctx = {
        "analysis_service": AIService()
    }
    result = await analyze_page_snapshot(ctx, test_snapshot.id)
    assert "Successfully" in result
    async with async_session() as session:
        snapshot = await session.get(PageSnapshot, test_snapshot.id)
        assert snapshot.content_analysis["analyzed_at"]