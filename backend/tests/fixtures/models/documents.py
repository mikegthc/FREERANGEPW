"""Document-related test fixtures.

This module provides fixtures for Document polymorphic types:
KeywordAnalysis, CompetitorAnalysis, and ContentOptimization.
"""

from datetime import datetime, timedelta

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.utils.common import get_n_lexorank
from src.app.models.enums import DocumentType
from src.app.models.seo import (
    Brief,
    CompetitorAnalysis,
    ContentOptimization,
    KeywordAnalysis,
    PerformanceMetrics,
    Project,
)
from src.app.models.tenant import Tenant
from src.app.models.tracked_page import TrackedPage
from src.app.models.user import User
from tests.factories import (
    CompetitorAnalysisFactory,
    ContentOptimizationFactory,
    DocumentRelationFactory,
    KeywordAnalysisFactory,
    PerformanceMetricsFactory,
    ProjectFactory,
    TrackedPageFactory,
)
from tests.factories.seo import (
    BriefFactory,
    EditablePageContentFactory,
    PageContentFactory,
    PageSnapshotFactory,
)


@pytest_asyncio.fixture
async def test_keyword_analysis(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> KeywordAnalysis:
    """Create a test KeywordAnalysis document.

    Returns a KeywordAnalysis instance for standalone keyword research.
    """
    keyword_analysis: KeywordAnalysis = KeywordAnalysisFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(keyword_analysis)
    await db_session.commit()
    await db_session.refresh(keyword_analysis)
    return keyword_analysis


@pytest_asyncio.fixture
async def test_competitor_analysis(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User
) -> CompetitorAnalysis:
    """Create a test CompetitorAnalysis document.

    Returns a CompetitorAnalysis instance for standalone competitor research.
    """
    competitor_analysis: CompetitorAnalysis = CompetitorAnalysisFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(competitor_analysis)
    await db_session.commit()
    await db_session.refresh(competitor_analysis)
    return competitor_analysis


@pytest_asyncio.fixture
async def test_tracked_page(db_session: AsyncSession, test_tenant: Tenant) -> TrackedPage:
    """Create a test TrackedPage.

    Returns a TrackedPage instance for page monitoring.
    """
    tracked_page: TrackedPage = TrackedPageFactory.build(
        tenant=test_tenant,
    )
    db_session.add(tracked_page)
    await db_session.commit()
    await db_session.refresh(tracked_page)
    return tracked_page


@pytest_asyncio.fixture
async def test_project(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Project:
    """Create a test Project.

    Returns a Project instance for organizing documents.
    """
    project: Project = ProjectFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


@pytest_asyncio.fixture
async def test_content_optimization(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User, test_brief: Brief
) -> ContentOptimization:
    """Create a basic ContentOptimization linked to a brief.

    Returns a ContentOptimization instance.
    """
    content_optimization: ContentOptimization = ContentOptimizationFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        title=test_brief.title,
        description=test_brief.description,
    )
    db_session.add(content_optimization)
    await db_session.commit()

    # Create DocumentRelation linking CO → Brief
    relation = DocumentRelationFactory.build(
        source_document=content_optimization,
        target_document=test_brief,
        relation_type=DocumentType.BRIEF,
    )
    db_session.add(relation)
    await db_session.commit()
    await db_session.refresh(content_optimization)
    return content_optimization


@pytest_asyncio.fixture
async def test_content_optimization_with_page_contents(
    db_session: AsyncSession, test_tenant: Tenant, test_user: User, test_brief: Brief
) -> ContentOptimization:
    """Create a ContentOptimization with 5 EditablePageContent items with ordered positions.

    Returns a ContentOptimization instance with page_contents.
    """
    content_optimization = ContentOptimizationFactory.build(
        tenant=test_tenant,
        created_by=test_user,
        title=test_brief.title,
        description=test_brief.description,
    )
    db_session.add(content_optimization)
    await db_session.commit()

    # Create DocumentRelation linking CO → Brief
    relation = DocumentRelationFactory.build(
        source_document=content_optimization,
        target_document=test_brief,
        relation_type=DocumentType.BRIEF,
    )
    db_session.add(relation)
    await db_session.commit()
    await db_session.refresh(content_optimization)

    # Generate lexorank positions
    positions = get_n_lexorank(n=5)

    # Create 5 EditablePageContent items with ordered positions
    for i, position in enumerate(positions):
        page_content = EditablePageContentFactory.build(
            document=content_optimization,
            position=position,
            type="paragraph" if i % 2 == 0 else "heading",
            level=2 if i % 2 == 1 else None,
            content=f"Test content {i}",
        )
        db_session.add(page_content)

    await db_session.commit()
    stmt = (
        select(ContentOptimization)
        .options(selectinload(ContentOptimization.page_contents))
        .where(ContentOptimization.id == content_optimization.id)
    )
    return (await db_session.execute(stmt)).scalar_one()


@pytest_asyncio.fixture
async def test_brief_with_snapshot(db_session: AsyncSession, test_tenant: Tenant, test_user: User) -> Brief:
    """Create a Brief with TrackedPage, PageSnapshot, and 5 PageContent items.

    This fixture is useful for testing initialize_from_brief functionality.
    """
    from src.app.models.tracked_page import TrackedPage

    # Create brief
    brief: Brief = BriefFactory.build(
        tenant=test_tenant,
        created_by=test_user,
    )
    db_session.add(brief)
    await db_session.commit()
    await db_session.refresh(brief)

    # Create tracked page linked to the brief
    # Note: We create directly instead of using TrackedPageFactory to avoid SubFactory issues
    tracked_page = TrackedPageFactory.build(
        tenant=test_tenant,
        document=brief,
        main_url="https://example.com/test-page",
        title="Test Page",
    )
    db_session.add(tracked_page)
    await db_session.commit()
    await db_session.refresh(tracked_page)

    # Create page snapshot
    snapshot = PageSnapshotFactory.build(
        tracked_page=tracked_page,
    )
    db_session.add(snapshot)
    await db_session.commit()
    await db_session.refresh(snapshot)

    # Generate lexorank positions
    positions = get_n_lexorank(n=5)

    # Create 5 PageContent items
    page_contents = []
    for i, position in enumerate(positions):
        page_content = PageContentFactory.build(
            snapshot=snapshot,
            position=position,
            type="paragraph" if i % 2 == 0 else "heading",
            level=2 if i % 2 == 1 else None,
            content=f"Snapshot content {i}",
        )
        db_session.add(page_content)
        page_contents.append(page_content)

    await db_session.commit()

    return brief


@pytest_asyncio.fixture
async def test_performance_metrics(db_session: AsyncSession, test_tracked_page: TrackedPage) -> PerformanceMetrics:
    """Create a test PerformanceMetrics instance.

    Returns a PerformanceMetrics instance linked to the test_tracked_page.
    """
    metrics: PerformanceMetrics = PerformanceMetricsFactory.build(tracked_page=test_tracked_page)

    db_session.add(metrics)
    await db_session.commit()
    await db_session.refresh(metrics)
    return metrics


@pytest_asyncio.fixture
async def test_performance_metrics_series(
    db_session: AsyncSession, test_tracked_page: TrackedPage
) -> list[PerformanceMetrics]:
    """Create 6 months of PerformanceMetrics for timeframe testing.

    Returns a list of PerformanceMetrics with dates spread across 6 months, useful for testing aggregation and
    timeframe-based queries.
    """

    metrics_list: list[PerformanceMetrics] = []
    base_date = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    for i in range(6):
        # Create metrics for each of the last 6 months
        month_date = base_date - timedelta(days=30 * i)
        metrics = PerformanceMetricsFactory.build(
            tracked_page=test_tracked_page,
            date=month_date,
            metrics={
                "organic_traffic": 1000 + (i * 100),
                "bounce_rate": 50.0 - (i * 2.0),
                "avg_time_on_page": 120 + (i * 10),
                "conversion_rate": 2.5 + (i * 0.5),
                "page_speed_score": 80 + i,
            },
        )
        db_session.add(metrics)
        metrics_list.append(metrics)

    await db_session.commit()
    for m in metrics_list:
        await db_session.refresh(m)

    return metrics_list
