"""Test data factories for creating test objects.

This package provides factory classes for creating test data with realistic values.
Each factory uses factory_boy's build() method to create model instances.

Usage:
    from tests.factories import UserFactory, BriefFactory

    # Build without persisting (unit tests)
    user = UserFactory.build()

    # Build and persist (integration tests)
    user = UserFactory.build(email="custom@example.com")
    db_session.add(user)
    await db_session.commit()
"""

from tests.factories.base import (
    BaseFactory,
    UserTrackedBaseFactory,
)
from tests.factories.seo import (
    BriefFactory,
    BriefKeywordFactory,
    BriefSectionFactory,
    CompetitorAnalysisFactory,
    ContentOptimizationFactory,
    DocumentFactory,
    DocumentRelationFactory,
    DocumentResourceFactory,
    EditablePageContentFactory,
    KeywordAnalysisFactory,
    KeywordFactory,
    PageContentFactory,
    PageSnapshotFactory,
    PerformanceMetricsFactory,
    PlacementFactory,
    ProjectFactory,
    SectionTemplateFactory,
    SnapshotHeadingFactory,
)
from tests.factories.serp import (
    BriefCompetitorFactory,
    CompetitorHeadingFactory,
    CompetitorPageFactory,
    CompetitorSnapshotFactory,
    CompetitorSnapshotKeywordFactory,
    SerpEntryFactory,
    SerpQueryFactory,
)
from tests.factories.tracked_page import TrackedPageFactory
from tests.factories.user import (
    TenantFactory,
    TenantUserFactory,
    UserFactory,
)

__all__ = [
    # Base classes
    "BaseFactory",
    "UserTrackedBaseFactory",
    # User factories
    "UserFactory",
    "TenantFactory",
    "TenantUserFactory",
    # Project factories
    "ProjectFactory",
    # Document factories
    "DocumentFactory",
    "DocumentRelationFactory",
    "BriefFactory",
    "ContentOptimizationFactory",
    "KeywordAnalysisFactory",
    "CompetitorAnalysisFactory",
    "DocumentResourceFactory",
    # Keyword factories
    "KeywordFactory",
    "BriefKeywordFactory",
    # Section factories
    "BriefSectionFactory",
    "SectionTemplateFactory",
    # Snapshot factories
    "PageSnapshotFactory",
    "SnapshotHeadingFactory",
    "PageContentFactory",
    "EditablePageContentFactory",
    # Placement factories
    "PlacementFactory",
    # Performance factories
    "PerformanceMetricsFactory",
    # SERP factories
    "SerpQueryFactory",
    "SerpEntryFactory",
    # Competitor factories
    "CompetitorPageFactory",
    "CompetitorSnapshotFactory",
    "BriefCompetitorFactory",
    "CompetitorHeadingFactory",
    "CompetitorSnapshotKeywordFactory",
    # Tracked page factories
    "TrackedPageFactory",
]
