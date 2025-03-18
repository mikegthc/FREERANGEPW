import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, AsyncGenerator, Dict, Optional
from urllib.parse import urlparse

import httpx
import pytest
import uvloop
from arq.connections import ArqRedis, RedisSettings, create_pool
from arq.worker import Retry, Worker
from bs4 import BeautifulSoup
from fakeredis import FakeServer
from fakeredis.aioredis import FakeConnection
from fastapi import FastAPI
from firecrawl import FirecrawlApp
from httpx import AsyncClient
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import ConnectionPool
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import src.app.core.worker.task_chain as tc
from src.app.core.worker.db import get_db_session
from src.app.core.worker.tasks.graph_orchestrator import process_brief_with_graph  # Graph-based orchestrator
from src.app.core.worker.tasks.serp_tasks import serp_api_search  # Internal function
from src.app.core.worker.tasks.competitor_tasks import competitor_page_scrape, analyze_competitor_content  # Competitor functions
from src.app.core.worker.tasks.page_analysis_tasks import extract_headings_from_snapshot, analyze_page_snapshot  # Page analysis functions
from src.app.core.worker.tasks.tracked_page_tasks import tracked_page_scrape  # Tracked page scraping
from src.app.core.worker.tasks.brief_tasks import attach_missing_sections  # Section attachment function
from src.app.core.worker.tasks.keyword_tasks import (
    extract_keywords,
    extract_keywords_from_snapshot,  # Keyword extraction function
    calculate_competitor_usage_and_gap,
    get_related_keywords_semrush,
    get_google_autocomplete_suggestions,
    generate_keywords_from_seed,
    get_keyword_intents,
    get_keyword_embeddings,
    score_keywords,
    get_keyword_data_from_semrush,
)
from src.app.models.enums import (CountryEnum, LanguageEnum, PageStatus,
                                  PageType)
from src.app.models.seo import (Brief, BriefKeyword, BriefSection, Keyword,
                                PageSnapshot, SnapshotHeading, Tenant,
                                TrackedPage)
from src.app.models.serp import (BriefCompetitor, CompetitorHeading,
                                 CompetitorPage, CompetitorSnapshot,
                                 CompetitorSnapshotKeyword, SerpEntry,
                                 SerpQuery)
from src.app.models.tenant_user import TenantUser
from src.app.models.user import User
from src.app.services.ai_service import (AIService, ContentAnalysisRequest,
                                         KeywordEmbeddingRequest,
                                         KeywordExtractionRequest,
                                         KeywordGenerationRequest)
from src.app.services.firecrawl import FirecrawlService
from src.app.services.semrush_service import (SemrushKeywordDataRequest,
                                              SemrushKeywordRequest,
                                              SemrushKeywordResponse,
                                              SemrushService)
from src.app.services.serp_service import (SerpApiKeywordRequest,
                                           SerpApiKeywordResponse,
                                           SerpApiRequest, SerpService)

mock_value: bool = False
ctx = {
    "ai_service": AIService(mock=mock_value),
    "firecrawl_service": FirecrawlService(mock=mock_value),
    "semrush_service": SemrushService(mock=mock_value),
    "serp_service": SerpService(mock=mock_value),
    'job_id': 'test_job_id'
}
@pytest.fixture(scope="session")
async def fake_redis_pool() -> AsyncGenerator[ConnectionPool, None]:
    """
    Get instance of a fake redis.

    :yield: FakeRedis instance.
    """
    server = FakeServer()
    server.connected = True
    pool = ConnectionPool(connection_class=FakeConnection, server=server)

    yield pool

    await pool.disconnect()

@pytest.fixture(scope="session")
async def fake_arq_redis(
    fake_redis_pool: ConnectionPool,
) -> AsyncGenerator[ConnectionPool, None]:
    """
    Get instance of a fake redis.

    :yield: FakeRedis instance.
    """
    pool = ArqRedis(pool_or_conn=fake_redis_pool)

    yield pool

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
        
        # Cleanup: User will be deleted after briefs are deleted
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
async def test_brief_keyword(test_brief):
    async with async_session() as session:
        try:
            kw1 = Keyword(
                keyword_text="versicherung",
                language="de",
                volume=10,
                kd=10,
            )
            kw2 = Keyword(
                keyword_text="kfz-versicherung",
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

            # Verify foreign key constraints
            stmt = select(BriefKeyword).join(Keyword).where(BriefKeyword.brief_id == test_brief.id)
            result = await session.execute(stmt)
            brief_keywords = result.scalars().all()
            assert len(brief_keywords) == 2, "Foreign key join should return both brief keywords"
            
            yield [kw1.id, kw2.id]
        except SQLAlchemyError as e:
            logging.error(f"Error in test_brief_keyword fixture: {str(e)}")
            raise
        finally:
            # Cleanup: Delete in correct order to respect foreign keys
            try:
                # First delete brief_keywords
                await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
                await session.commit()
                
                # Then delete keywords
                await session.execute(delete(Keyword).where(Keyword.id.in_([kw1.id, kw2.id])))
                await session.commit()
            except SQLAlchemyError as e:
                logging.error(f"Error during cleanup in test_brief_keyword fixture: {str(e)}")
                # Attempt to rollback if commit failed
                await session.rollback()
                raise

@pytest.fixture(scope="session")
async def test_brief_keyword_no_intent(test_brief):
    async with async_session() as session:
        try:
            kw1 = Keyword(
                keyword_text="versicherung",
                language="de",
                volume=10,
                kd=10,
            )
            kw2 = Keyword(
                keyword_text="kfz-versicherung",
                language="de",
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
                is_primary=True
            )
            brief_kw2 = BriefKeyword(
                brief_id=test_brief.id,
                keyword_id=kw2.id,
                volume=1000,
                kd=10,
                cosine_similarity=0.5,
            )
            session.add_all([brief_kw1, brief_kw2])
            await session.commit()

            # Verify foreign key constraints
            stmt = select(BriefKeyword).join(Keyword).where(BriefKeyword.brief_id == test_brief.id)
            result = await session.execute(stmt)
            brief_keywords = result.scalars().all()
            assert len(brief_keywords) == 2, "Foreign key join should return both brief keywords"
            
            yield [kw1.id, kw2.id]
        except SQLAlchemyError as e:
            logging.error(f"Error in test_brief_keyword fixture: {str(e)}")
            raise
        finally:
            # Cleanup: Delete in correct order to respect foreign keys
            try:
                # First delete brief_keywords
                await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
                await session.commit()
                
                # Then delete keywords
                await session.execute(delete(Keyword).where(Keyword.id.in_([kw1.id, kw2.id])))
                await session.commit()
            except SQLAlchemyError as e:
                logging.error(f"Error during cleanup in test_brief_keyword fixture: {str(e)}")
                # Attempt to rollback if commit failed
                await session.rollback()
                raise

@pytest.fixture(scope="session")
async def test_brief(test_tenant, test_user):
    async with async_session() as session:
        # Create a test brief
        test_brief = Brief(
            title="Test Brief",
            focus_keyword="insurance",
            country=CountryEnum.US,
            language=LanguageEnum.EN,
            tenant_id=test_tenant.id,
            created_by_id=test_user.id
        )
        
        session.add(test_brief)
        await session.commit()
        await session.refresh(test_brief)
        
        yield test_brief
        
        # Cleanup: First delete brief_keywords (handled by test_brief_keyword fixture)
        # Then delete the brief
        await session.delete(test_brief)
        await session.commit()

@pytest.fixture(scope="session")
async def test_tracked_page(test_brief, test_tenant):
    async with async_session() as session:
        tracked_page = TrackedPage(
            tenant_id=test_tenant.id,
            brief_id=test_brief.id,
            main_url="https://www.allianz.de/auto/kfz-versicherung/",
            language=LanguageEnum.DE,
            page_type=PageType.PRODUCT,
            status=PageStatus.ACTIVE,
        )
        session.add(tracked_page)
        await session.commit()
        yield tracked_page
        
        # Cleanup
        await session.delete(tracked_page)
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
            markdown_content="Banana Apple Truck Book Mathematics Compensation Moisturizer Insurance Car Plan Versicherung",
            page_metadata={},
            scraped_at=datetime.now(),
        )
        session.add(snapshot)
        await session.commit()
        yield snapshot
        
        # Cleanup
        await session.delete(snapshot)
        await session.commit()

@pytest.fixture(scope="session")
async def test_tracked_page(test_snapshot, test_brief, test_tenant):
    async with async_session() as session:
        tracked_page = TrackedPage(
            tenant_id=test_tenant.id,
            brief_id=test_brief.id,
            main_url="https://www.allianz.de/auto/kfz-versicherung/",
            language=LanguageEnum.DE,
            page_type=PageType.PRODUCT,
            status=PageStatus.ACTIVE,

        )
        session.add(tracked_page)
        await session.commit()
        yield tracked_page
        
        # Cleanup
        await session.delete(tracked_page)
        await session.commit()

@pytest.fixture(scope="session")
async def test_serp_query(test_brief):
    async with async_session() as session:
        serp_query = SerpQuery(
            brief_id=test_brief.id,
            query="insurance",
            location="US",
            language="en",
            device=DeviceEnum.DESKTOP,
        )
        session.add(serp_query)
        await session.commit()
        yield serp_query
        
        # Cleanup
        await session.delete(serp_query)
        await session.commit()

@pytest.fixture(scope="session")
async def test_serp_entry(test_serp_query):
    async with async_session() as session:
        serp_entries = []
        for i in range(5):
            serp_entry = SerpEntry(
                serp_query_id=test_serp_query.id,
                position=i+1,
                title=f"Test Title {i}",
                url=f"https://www.example.com/{i}",
            )
            session.add(serp_entry)
            await session.commit()
        yield serp_entries
        
        # Cleanup
        for serp_entry in serp_entries:
            await session.delete(serp_entry)
        await session.commit()

@pytest.fixture(scope="session")
async def test_competitor_snapshot(test_serp_entry, test_brief):
    async with async_session() as session:
        for entry in test_serp_entry:
            competitor_page = CompetitorPage(
                tenant_id=test_tenant.id,
                brief_id=test_brief.id,
                main_url=entry.url,
                language=LanguageEnum.DE,
                page_type=PageType.PRODUCT,
                status=PageStatus.ACTIVE,
            )
            session.add(competitor_page)
            await session.commit()
@pytest.mark.asyncio(loop_scope="session")
async def test_score_keywords(test_brief, test_brief_keyword) -> None:
    async with async_session() as session:
        result = await score_keywords(ctx, test_brief.id)
        assert "Scored keywords" in result

        stmt = select(BriefKeyword.score).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        scores = result.scalars().all()
        assert len(scores) == 2
        assert all(scores)
        print(scores)

@pytest.mark.asyncio(loop_scope="session")
async def test_analyze_page_snapshot(test_snapshot) -> None:
    result = await analyze_page_snapshot(ctx, test_snapshot.id)
    assert "Successfully" in result
    async with async_session() as session:
        snapshot = await session.get(PageSnapshot, test_snapshot.id)
        assert snapshot.content_analysis["analyzed_at"]

@pytest.mark.asyncio(loop_scope="session")
async def test_extract_keywords_from_snapshot(test_snapshot, test_brief) -> None:
    result = await extract_keywords_from_snapshot(ctx, snapshot_id=test_snapshot.id, source='domestic', brief_id=test_brief.id)
    
    assert "Successfully" in result

    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()

@pytest.mark.asyncio(loop_scope="session")
async def test_get_keyword_intents(test_brief, test_brief_keyword_no_intent) -> None:

    result = await get_keyword_intents(ctx, brief_id=test_brief.id, keyword_ids=test_brief_keyword_no_intent)
    assert "Error" not in result

    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        assert any([keyword.intent for keyword in keywords])
        # breakpoint()
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()

@pytest.mark.asyncio(loop_scope="session")
async def test_get_keyword_embeddings(test_brief, test_brief_keyword_no_intent) -> None:

    result = await get_keyword_embeddings(ctx, brief_id=test_brief.id, keyword_ids=test_brief_keyword_no_intent)
    assert "Error" not in result

    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        assert len(keywords) == len(test_brief_keyword_no_intent)
        scores = [keyword.cosine_similarity for keyword in keywords]
        print(scores)
        assert all(scores)
        # breakpoint()
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()        

@pytest.mark.asyncio(loop_scope="session")
async def test_get_keyword_data(test_brief, test_brief_keyword_no_intent) -> None:

    result = await get_keyword_data_from_semrush(ctx, brief_id= test_brief.id, keyword_ids=test_brief_keyword_no_intent)
    assert "Error" not in result

    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        assert len(keywords) == len(test_brief_keyword_no_intent)
        volumes = [keyword.volume for keyword in keywords]
        assert all(volumes)
        kds = [keyword.kd for keyword in keywords]
        assert all(kds)
        # breakpoint()
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()        

@pytest.mark.asyncio(loop_scope="session")
async def test_get_related_keywords_semrush(test_brief) -> None:
    
    result = await get_related_keywords_semrush(ctx, brief_id= test_brief.id)
    assert "Error" not in result

    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        assert any([keyword.volume for keyword in keywords])
        assert any([keyword.kd for keyword in keywords])
        # breakpoint()
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()

@pytest.mark.asyncio(loop_scope='session')
async def test_get_google_autocomplete_suggestions(test_brief) -> None:

    result = await get_google_autocomplete_suggestions(ctx, brief_id=test_brief.id)
    assert result
    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        # breakpoint()
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()

@pytest.mark.asyncio(loop_scope='session')
async def test_generate_keywords_from_seed(test_brief, test_brief_keyword)-> None:
    
    result = await generate_keywords_from_seed(ctx, brief_id=test_brief.id, seed_keyword_id=test_brief_keyword[1])
    assert result
    async with async_session() as session:
        # Verify keywords were created
        stmt = select(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(stmt)
        keywords = result.scalars().all()
        assert keywords
        assert all([kw.intent for kw in keywords])
        # Get all keyword IDs to clean up
        keyword_ids = select(Keyword.id).join(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id)
        result = await session.execute(keyword_ids)
        kw_ids = result.scalars().all()
        
        # Clean up in correct order
        await session.execute(delete(BriefKeyword).where(BriefKeyword.brief_id == test_brief.id))
        await session.commit()
        
        await session.execute(delete(Keyword).where(Keyword.id.in_(kw_ids)))
        await session.commit()

@pytest.mark.asyncio(loop_scope='session')
async def test_calculate_competitor_usage_and_gap():
    result = await calculate_competitor_usage_and_gap(ctx, brief_id=test_brief.id)
    assert "Error" not in result

@pytest.mark.asyncio(loop_scope='session')
async def test_process_brief_with_graph(test_brief, test_brief_keyword, test_tracked_page, fake_arq_redis):
    """Test the graph-based brief processing function."""
    print("ID ###", test_brief.id)
    ctx['redis'] = fake_arq_redis
    result = await process_brief_with_graph(ctx, brief_id=test_brief.id)
    assert result