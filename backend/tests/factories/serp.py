"""Factories for SERP, Competitor, and TrackedPage models."""

from datetime import UTC, datetime

import factory
from faker import Faker

from src.app.models.enums import LanguageEnum, PageStatus, PageType
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorHeading,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
    SerpEntry,
    SerpQuery,
)
from src.app.models.tracked_page import TrackedPage
from tests.factories.base import BaseFactory
from tests.factories.seo import BriefFactory

fake = Faker()


class SerpQueryFactory(BaseFactory):
    """Factory for creating SerpQuery instances."""

    class Meta:
        model = SerpQuery

    document = factory.SubFactory("tests.factories.seo.DocumentFactory")
    query = factory.LazyFunction(lambda: fake.sentence(nb_words=3))
    location = factory.LazyFunction(
        lambda: fake.random_element(
            ["Germany", "United States", "United Kingdom", "France"]
        )
    )
    language = factory.LazyFunction(
        lambda: fake.random_element(["de", "en", "fr", "es"])
    )
    device = factory.LazyFunction(
        lambda: fake.random_element(["desktop", "mobile", "tablet"])
    )


class CompetitorPageFactory(BaseFactory):
    """Factory for creating CompetitorPage instances."""

    class Meta:
        model = CompetitorPage

    url = factory.Sequence(lambda n: f"https://competitor{n}.example.com/page")
    domain = factory.LazyAttribute(
        lambda obj: (
            obj.url.split("//")[1].split("/")[0] if obj.url else fake.domain_name()
        )
    )
    is_active = True
    page_metadata = factory.LazyFunction(
        lambda: {
            "title": fake.sentence(nb_words=6),
            "description": fake.paragraph(nb_sentences=2),
        }
    )


class SerpEntryFactory(BaseFactory):
    """Factory for creating SerpEntry instances."""

    class Meta:
        model = SerpEntry

    serp_query = factory.SubFactory(SerpQueryFactory)
    competitor_page = factory.SubFactory(CompetitorPageFactory)
    rank = factory.Sequence(lambda n: n + 1)
    url = factory.LazyFunction(fake.url)
    domain = factory.LazyFunction(fake.domain_name)
    snippet = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
    title = factory.LazyFunction(lambda: fake.sentence(nb_words=6))


class BriefCompetitorFactory(BaseFactory):
    """Factory for creating BriefCompetitor instances."""

    class Meta:
        model = BriefCompetitor

    document = factory.SubFactory(BriefFactory)
    competitor_page = factory.SubFactory(CompetitorPageFactory)
    is_primary = False
    source = "serp"
    first_seen = factory.LazyFunction(lambda: datetime.now(UTC))
    last_seen = factory.LazyFunction(lambda: datetime.now(UTC))
    latest_rank = factory.LazyFunction(lambda: fake.random_int(min=1, max=100))


class CompetitorSnapshotFactory(BaseFactory):
    """Factory for creating CompetitorSnapshot instances."""

    class Meta:
        model = CompetitorSnapshot

    competitor_page = factory.SubFactory(CompetitorPageFactory)
    scraped_at = factory.LazyFunction(lambda: datetime.now(UTC))
    raw_html = factory.LazyFunction(
        lambda: f"<html><head><title>{fake.sentence()}</title></head><body>{fake.paragraph()}</body></html>"
    )
    cleaned_html = factory.LazyFunction(lambda: f"<body>{fake.paragraph()}</body>")
    markdown_content = factory.LazyFunction(
        lambda: f"# {fake.sentence()}\n\n{fake.paragraph()}"
    )
    page_metadata = factory.LazyFunction(
        lambda: {
            "title": fake.sentence(nb_words=6),
            "description": fake.paragraph(nb_sentences=2),
        }
    )
    content_hash = factory.LazyFunction(fake.sha256)
    status = "pending"
    content_analysis = factory.LazyFunction(
        lambda: {
            "version": "1.0",
            "analyzed_at": None,
            "structured_data": {
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
                "summary": {
                    "total_schemas": 0,
                    "schema_types": [],
                    "implementation_counts": {},
                },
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
        }
    )
    analysis_status = "pending"


class CompetitorHeadingFactory(BaseFactory):
    """Factory for creating CompetitorHeading instances."""

    class Meta:
        model = CompetitorHeading

    competitor_snapshot = factory.SubFactory(CompetitorSnapshotFactory)
    level = factory.LazyFunction(lambda: fake.random_int(min=1, max=6))
    text = factory.LazyFunction(lambda: fake.sentence(nb_words=5))
    position = factory.Sequence(lambda n: n)
    created_at = factory.LazyFunction(lambda: datetime.now(UTC))
    updated_at = factory.LazyFunction(lambda: datetime.now(UTC))
    is_deleted = False


class CompetitorSnapshotKeywordFactory(BaseFactory):
    """Factory for creating CompetitorSnapshotKeyword instances."""

    class Meta:
        model = CompetitorSnapshotKeyword

    competitor_snapshot = factory.SubFactory(CompetitorSnapshotFactory)
    keyword = factory.SubFactory("tests.factories.seo.KeywordFactory")
    coverage_score = factory.LazyFunction(
        lambda: fake.pyfloat(min_value=0, max_value=1, right_digits=4)
    )
    created_at = factory.LazyFunction(lambda: datetime.now(UTC))
    updated_at = factory.LazyFunction(lambda: datetime.now(UTC))
