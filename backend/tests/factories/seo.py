"""Factories for SEO document models."""

from datetime import UTC, datetime

import factory
from faker import Faker

from src.app.models.enums import CountryEnum, DocumentType, LanguageEnum
from src.app.models.seo import (
    Brief,
    BriefKeyword,
    BriefSection,
    CompetitorAnalysis,
    ContentOptimization,
    Document,
    DocumentRelation,
    DocumentResource,
    EditablePageContent,
    Keyword,
    KeywordAnalysis,
    PageContent,
    PageSnapshot,
    PerformanceMetrics,
    Placement,
    Project,
    SectionTemplate,
    SnapshotHeading,
)
from tests.factories.base import BaseFactory, UserTrackedBaseFactory
from tests.factories.tracked_page import TrackedPageFactory
from tests.factories.user import TenantFactory

fake = Faker()


class ProjectFactory(UserTrackedBaseFactory):
    """Factory for creating Project instances."""

    class Meta:
        model = Project

    tenant = factory.SubFactory(TenantFactory)
    title = factory.LazyFunction(lambda: fake.sentence(nb_words=4))
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))


class BaseDocumentFactory(UserTrackedBaseFactory):
    """Base factory for Document models."""

    class Meta:
        abstract = True

    type = DocumentType.BRIEF
    title = factory.LazyFunction(lambda: fake.sentence(nb_words=4))
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
    status = "draft"
    focus_keyword = factory.LazyFunction(lambda: fake.word())
    display = True
    project: Project | None = None
    tenant = factory.SubFactory(TenantFactory)


class DocumentFactory(BaseDocumentFactory):
    """Factory for creating Document instances."""

    class Meta:
        model = Document


class DocumentRelationFactory(BaseFactory):
    """Factory for creating DocumentRelation instances."""

    class Meta:
        model = DocumentRelation

    source_document = factory.SubFactory(DocumentFactory)
    target_document = factory.SubFactory(DocumentFactory)
    relation_type = DocumentType.BRIEF


class BriefFactory(BaseDocumentFactory):
    """Factory for creating Brief instances."""

    class Meta:
        model = Brief

    priority = factory.LazyFunction(lambda: fake.random_int(min=1, max=5))
    country = CountryEnum.DE
    language = LanguageEnum.DE


class ContentOptimizationFactory(BaseDocumentFactory):
    """Factory for creating ContentOptimization instances."""

    class Meta:
        model = ContentOptimization
        exclude = "focus_keyword"

    # Document fields
    type = DocumentType.CONTENT_OPTIMIZATION

    # ContentOptimization-specific fields
    meta_title = factory.LazyFunction(lambda: fake.sentence(nb_words=6))
    meta_description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))


class KeywordAnalysisFactory(BaseDocumentFactory):
    """Factory for creating KeywordAnalysis instances."""

    class Meta:
        model = KeywordAnalysis

    # Document fields
    type = DocumentType.KEYWORD_ANALYSIS

    # KeywordAnalysis-specific fields
    country = CountryEnum.DE
    language = LanguageEnum.DE


class CompetitorAnalysisFactory(BaseDocumentFactory):
    """Factory for creating CompetitorAnalysis instances."""

    class Meta:
        model = CompetitorAnalysis

    # Document fields
    type = DocumentType.COMPETITOR_ANALYSIS

    # CompetitorAnalysis-specific fields
    country = CountryEnum.DE
    language = LanguageEnum.DE


class KeywordFactory(BaseFactory):
    """Factory for creating Keyword instances."""

    class Meta:
        model = Keyword

    keyword_text = factory.Sequence(lambda n: f"keyword{n}")
    language = "de"
    volume = factory.LazyFunction(lambda: fake.random_int(min=100, max=10000))
    kd = factory.LazyFunction(lambda: fake.random_int(min=1, max=100))
    score = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    intent = factory.LazyFunction(
        lambda: fake.random_element(["informational", "transactional", "navigational", "commercial"])
    )
    suggested = False
    ai_suggested = False


class BriefKeywordFactory(BaseFactory):
    """Factory for creating BriefKeyword instances."""

    class Meta:
        model = BriefKeyword

    document = factory.SubFactory(BriefFactory)
    keyword = factory.SubFactory(KeywordFactory)
    volume = factory.LazyFunction(lambda: fake.random_int(min=100, max=10000))
    kd = factory.LazyFunction(lambda: fake.random_int(min=1, max=100))
    score = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    rankability_score = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    opportunity_score = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    strategic_fit_score = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    cosine_similarity = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=1, right_digits=4))
    intent = factory.LazyFunction(
        lambda: fake.random_element(["informational", "transactional", "navigational", "commercial"])
    )
    suggested = False
    ai_suggested = False
    competitor_usage: dict | None = None
    is_primary = False
    source = "semrush"
    status = "completed"


class BriefSectionFactory(BaseFactory):
    """Factory for creating BriefSection instances."""

    class Meta:
        model = BriefSection

    document = factory.SubFactory(BriefFactory)
    name = factory.LazyFunction(
        lambda: fake.random_element(["overview", "performance", "keywords", "competitors", "recommendations"])
    )
    content = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=5))
    display = True
    template = factory.SubFactory("tests.factories.seo.SectionTemplateFactory")


class PageSnapshotFactory(BaseFactory):
    """Factory for creating PageSnapshot instances."""

    class Meta:
        model = PageSnapshot

    tracked_page = factory.SubFactory(TrackedPageFactory)
    url = factory.LazyFunction(fake.url)
    title = factory.LazyFunction(lambda: fake.sentence(nb_words=6))
    content = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=10))
    content_hash = factory.LazyFunction(fake.sha256)
    raw_html = factory.LazyFunction(lambda: f"<html><body>{fake.paragraph()}</body></html>")
    cleaned_html = factory.LazyFunction(lambda: f"<body>{fake.paragraph()}</body>")
    page_metadata = factory.LazyFunction(
        lambda: {
            "title": fake.sentence(nb_words=6),
            "description": fake.paragraph(nb_sentences=2),
            "canonical": fake.url(),
        }
    )
    scraped_at = factory.LazyFunction(lambda: datetime.now(UTC))
    status = "completed"
    markdown_content = factory.LazyFunction(lambda: f"# {fake.sentence()}\n\n{fake.paragraph()}")
    content_analysis = factory.LazyFunction(
        lambda: {
            "version": "1.0",
            "analyzed_at": None,
            "structured_data": {
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
            },
            "content_elements": {
                "faqs": {"count": 0, "items": [], "has_schema_markup": False},
                "images": {"count": 0, "with_alt": 0, "details": []},
                "tables": {"count": 0, "with_headers": 0, "details": []},
                "links": {
                    "internal_count": 0,
                    "external_count": 0,
                    "internal_links": [],
                    "external_links": [],
                },
                "ctas": {"count": 0, "items": [], "by_section": {}},
            },
            "seo_metrics": {
                "text_html_ratio": None,
                "word_count": None,
                "heading_structure": {
                    "h1_count": 0,
                    "h2_count": 0,
                    "h3_count": 0,
                    "h4_count": 0,
                    "h5_count": 0,
                    "h6_count": 0,
                },
                "keyword_density": {},
                "meta_tags": {
                    "title": None,
                    "description": None,
                    "robots": None,
                    "canonical": None,
                },
            },
            "performance_metrics": {
                "load_time": None,
                "page_size": None,
                "resource_counts": {
                    "scripts": 0,
                    "stylesheets": 0,
                    "images": 0,
                    "fonts": 0,
                },
            },
        },
    )


class SnapshotHeadingFactory(BaseFactory):
    """Factory for creating SnapshotHeading instances."""

    class Meta:
        model = SnapshotHeading

    snapshot = factory.SubFactory(PageSnapshotFactory)
    level = factory.LazyFunction(lambda: fake.random_int(min=1, max=6))
    text = factory.LazyFunction(lambda: fake.sentence(nb_words=5))
    position = factory.Sequence(lambda n: n)


class PlacementFactory(BaseFactory):
    """Factory for creating Placement instances."""

    class Meta:
        model = Placement

    brief_keyword = factory.SubFactory(BriefKeywordFactory)
    heading = factory.SubFactory(SnapshotHeadingFactory)
    manual = False
    tracked_page = factory.SubFactory(TrackedPageFactory)
    keyword = factory.SubFactory(KeywordFactory)
    position = factory.Sequence(lambda n: n + 1)
    date = factory.LazyFunction(lambda: datetime.now(UTC))


class PerformanceMetricsFactory(BaseFactory):
    """Factory for creating PerformanceMetrics instances."""

    class Meta:
        model = PerformanceMetrics

    tracked_page = factory.SubFactory(TrackedPageFactory)
    date = factory.LazyFunction(datetime.now)
    impressions = factory.LazyFunction(lambda: fake.random_int(min=100, max=10000))
    clicks = factory.LazyFunction(lambda: fake.random_int(min=10, max=1000))
    ctr = factory.LazyFunction(lambda: fake.pyfloat(min_value=0, max_value=100, right_digits=2))
    position = factory.LazyFunction(lambda: fake.pyfloat(min_value=1, max_value=100, right_digits=1))
    metrics = factory.LazyFunction(
        lambda: {
            "organic_traffic": fake.random_int(min=100, max=10000),
            "bounce_rate": float(fake.pyfloat(min_value=20, max_value=80, right_digits=2)),
            "avg_time_on_page": fake.random_int(min=30, max=300),
            "conversion_rate": float(fake.pyfloat(min_value=0.5, max_value=10, right_digits=2)),
            "page_speed_score": fake.random_int(min=50, max=100),
        }
    )
    insights: str | None = None
    ai_insights: dict | None = None
    source = "gsc"


class SectionTemplateFactory(BaseFactory):
    """Factory for creating SectionTemplate instances."""

    class Meta:
        model = SectionTemplate

    section_type = factory.Sequence(lambda n: f"section_type_{n}")
    language = LanguageEnum.DE
    default_text = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=3))


class DocumentResourceFactory(BaseFactory):
    """Factory for creating DocumentResource instances."""

    class Meta:
        model = DocumentResource

    document = factory.SubFactory(DocumentFactory)
    resource_type = factory.LazyFunction(lambda: fake.random_element(["image", "link", "file", "reference"]))
    content = factory.LazyFunction(
        lambda: {
            "url": fake.url(),
            "title": fake.sentence(nb_words=4),
        }
    )


class PageContentFactory(BaseFactory):
    """Factory for creating PageContent instances."""

    class Meta:
        model = PageContent

    snapshot = factory.SubFactory(PageSnapshotFactory)
    type = factory.LazyFunction(lambda: fake.random_element(["heading", "paragraph", "list", "image"]))
    position = factory.Sequence(lambda n: str(n))
    content = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=3))


class EditablePageContentFactory(BaseFactory):
    """Factory for creating EditablePageContent instances."""

    class Meta:
        model = EditablePageContent

    document = factory.SubFactory(ContentOptimizationFactory)
    type = factory.LazyFunction(lambda: fake.random_element(["heading", "paragraph", "list", "image"]))
    position = factory.Sequence(lambda n: str(n))
    content = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=3))
