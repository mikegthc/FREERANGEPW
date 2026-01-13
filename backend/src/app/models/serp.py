from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import Base
from ..core.utils.common import get_nested

if TYPE_CHECKING:
    from .seo import Brief, KeywordAnalysis, Document, Keyword


class SerpQuery(Base):
    __tablename__ = "serp_query"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True, nullable=False)
    query: Mapped[str] = mapped_column(String, nullable=False)
    location: Mapped[str] = mapped_column(String, nullable=False)
    language: Mapped[str] = mapped_column(String, nullable=False)
    device: Mapped[str] = mapped_column(String, nullable=False)

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document", foreign_keys=[document_id], overlaps="serp_queries"
    )
    serp_entries: Mapped[list["SerpEntry"]] = relationship(
        "SerpEntry", back_populates="serp_query", cascade="all, delete-orphan"
    )

    # Convenience property to access brief when document is a Brief
    @property
    def brief(self) -> "Brief | None":
        """Get the brief if the document is of type Brief."""
        from .seo import DocumentType
        doc = self.document
        if doc and doc.type == DocumentType.BRIEF:
            return cast("Brief", doc)
        return None

    # Convenience property to access keyword analysis when document is a KeywordAnalysis
    @property
    def keyword_analysis(self) -> "KeywordAnalysis | None":
        """Get the keyword analysis if the document is of type KeywordAnalysis."""
        from .seo import DocumentType

        doc = self.document
        if doc and doc.type == DocumentType.KEYWORD_ANALYSIS:
            return cast("KeywordAnalysis", doc)
        return None


class SerpEntry(Base):
    __tablename__ = "serp_entry"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    serp_query_id: Mapped[int] = mapped_column(ForeignKey("serp_query.id"), nullable=False)
    competitor_page_id: Mapped[int] = mapped_column(ForeignKey("competitor_pages.id"), nullable=True)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    url: Mapped[str] = mapped_column(String, nullable=False)
    domain: Mapped[str] = mapped_column(String, nullable=False)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)

    # Relationships
    serp_query: Mapped[SerpQuery] = relationship("SerpQuery", back_populates="serp_entries")
    competitor_page: Mapped["CompetitorPage"] = relationship("CompetitorPage", back_populates="serp_entries")


class BriefCompetitor(Base):
    """Model for tracking competitors associated with documents (briefs)."""

    __tablename__ = "brief_competitors"
    __table_args__ = (
        UniqueConstraint("document_id", "competitor_page_id", name="uq_document_competitor"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True, nullable=False)
    competitor_page_id: Mapped[int] = mapped_column(ForeignKey("competitor_pages.id"), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default="serp")  # 'serp', 'manual', 'suggested'
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    latest_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latest_serp_check: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    competitor_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # AI-generated insights about this competitor in relation to the document
    ai_insights: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
        default=None,
        comment="Store competitor-specific AI insights, e.g., { language: 'en', summary: '...', analysis: {...} }",
    )

    # Relationships
    document: Mapped["Document"] = relationship(
        "Document", foreign_keys=[document_id], overlaps="competitors"
    )
    competitor_page: Mapped["CompetitorPage"] = relationship("CompetitorPage", back_populates="briefs")

    # Convenience property to access brief when document is a Brief
    @property
    def brief(self) -> "Brief | None":
        """Get the brief if the document is of type Brief."""
        from .seo import DocumentType
        doc = self.document
        if doc and doc.type == DocumentType.BRIEF:
            return cast("Brief", doc)
        return None

    # Convenience property to access keyword analysis when document is a KeywordAnalysis
    @property
    def keyword_analysis(self) -> "KeywordAnalysis | None":
        """Get the keyword analysis if the document is of type KeywordAnalysis."""
        from .seo import DocumentType

        doc = self.document
        if doc and doc.type == DocumentType.KEYWORD_ANALYSIS:
            return cast("KeywordAnalysis", doc)
        return None


class CompetitorPage(Base):
    """Model for competitor pages found in SERP results."""

    __tablename__ = "competitor_pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    page_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Relationships
    serp_entries: Mapped[list[SerpEntry]] = relationship("SerpEntry", back_populates="competitor_page")
    snapshots: Mapped[list["CompetitorSnapshot"]] = relationship(
        "CompetitorSnapshot", back_populates="competitor_page", cascade="all, delete-orphan"
    )
    briefs: Mapped[list[BriefCompetitor]] = relationship(
        "BriefCompetitor", back_populates="competitor_page", cascade="all, delete-orphan"
    )


class CompetitorSnapshot(Base):
    __tablename__ = "competitor_snapshots"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    competitor_page_id: Mapped[int] = mapped_column(Integer, ForeignKey("competitor_pages.id"), nullable=False)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    raw_html: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_html: Mapped[str] = mapped_column(Text, nullable=False)
    markdown_content: Mapped[str] = mapped_column(Text, nullable=True)
    page_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    error_message: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Analysis data in JSON format
    content_analysis: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
        default={
            "version": "1.0",
            "analyzed_at": None,
            "structured_data": {
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
                "summary": {"total_schemas": 0, "schema_types": [], "implementation_counts": {}},
            },
            "content_elements": {
                "faqs": {"count": 0, "items": [], "has_schema_markup": False},
                "images": {"count": 0, "with_alt": 0, "details": []},
                "tables": {"count": 0, "with_headers": 0, "details": []},
                "links": {"internal_count": 0, "external_count": 0, "internal_links": [], "external_links": []},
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
                "meta_tags": {"title": None, "description": None, "robots": None, "canonical": None},
            },
            "performance_metrics": {
                "load_time": None,
                "page_size": None,
                "resource_counts": {"scripts": 0, "stylesheets": 0, "images": 0, "fonts": 0},
            },
        },
    )
    analysis_status: Mapped[str] = mapped_column(String, nullable=True, default="pending")
    analyzed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    competitor_page: Mapped[CompetitorPage] = relationship("CompetitorPage", back_populates="snapshots")
    headings: Mapped[list["CompetitorHeading"]] = relationship(
        "CompetitorHeading", back_populates="competitor_snapshot", cascade="all, delete-orphan"
    )
    snapshot_keywords: Mapped[list["CompetitorSnapshotKeyword"]] = relationship(
        "CompetitorSnapshotKeyword", back_populates="competitor_snapshot", cascade="all, delete-orphan"
    )

    @property
    def faq_count(self) -> int | None:
        """Get FAQ count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "faqs", "count"])

    @property
    def image_count(self) -> int | None:
        """Get image count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "images", "count"])

    @property
    def table_count(self) -> int | None:
        """Get table count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "tables", "count"])

    @property
    def internal_link_count(self) -> int | None:
        """Get internal link count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "links", "internal_count"])

    @property
    def external_link_count(self) -> int | None:
        """Get external link count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "links", "external_count"])

    @property
    def cta_count(self) -> int | None:
        """Get CTA count from content analysis."""
        return get_nested(self.content_analysis or {}, ["content_elements", "ctas", "count"])


class CompetitorHeading(Base):
    __tablename__ = "competitor_headings"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    competitor_snapshot_id: Mapped[int] = mapped_column(ForeignKey("competitor_snapshots.id"), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    # Relationships
    competitor_snapshot: Mapped[CompetitorSnapshot] = relationship("CompetitorSnapshot", back_populates="headings")


class CompetitorSnapshotKeyword(Base):
    __tablename__ = "competitor_snapshot_keywords"
    __table_args__ = (
        UniqueConstraint("competitor_snapshot_id", "keyword_id", name="uq_competitor_snapshot_keyword"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    competitor_snapshot_id: Mapped[int] = mapped_column(Integer, ForeignKey("competitor_snapshots.id"), nullable=False)
    keyword_id: Mapped[int] = mapped_column(Integer, ForeignKey("keyword.id"), nullable=False)
    coverage_score: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    # Relationships
    competitor_snapshot: Mapped[CompetitorSnapshot] = relationship(
        "CompetitorSnapshot", back_populates="snapshot_keywords"
    )
    keyword: Mapped["Keyword"] = relationship("Keyword", backref="competitor_snapshots")
