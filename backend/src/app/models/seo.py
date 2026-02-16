"""SEO models."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, ClassVar, cast

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy import Enum as SQLAlchemyEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy_utils import generic_relationship

from src.app.models.tenant import TenantSpendingEvent

from ..core.db.base_model import Base, UserTrackedBase
from ..core.utils.common import get_nested
from .enums import CountryEnum, DocumentType, LanguageEnum

if TYPE_CHECKING:
    from .serp import BriefCompetitor, CompetitorPage, SerpQuery
    from .tenant import Tenant
    from .tracked_page import TrackedPage
    from .user import User


class Project(UserTrackedBase):
    """SEO Project model."""

    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    tenant: Mapped["Tenant"] = relationship("Tenant")
    documents: Mapped[list["Document"]] = relationship(
        "Document", back_populates="project"
    )

    @validates("title")
    def validate_name(self, key: str, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Project title cannot be empty.")
        return value.strip()


class Document(UserTrackedBase):
    """Everything that behaves like a document lives here."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    type: Mapped[DocumentType] = mapped_column(
        SQLAlchemyEnum(DocumentType, name="document_type", postgresql_enum=True),
        nullable=False,
    )  # polymorphic discriminator
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id"), index=True, nullable=True
    )

    # Shared fields across all document types
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft")
    focus_keyword: Mapped[str | None] = mapped_column(String(255), nullable=True)
    display: Mapped[bool] = mapped_column(Boolean, default=True)

    resources: Mapped[list["DocumentResource"]] = relationship(
        "DocumentResource", back_populates="document"
    )
    project: Mapped["Project"] = relationship(
        "Project", back_populates="documents", foreign_keys=[project_id]
    )
    tenant: Mapped["Tenant"] = relationship("Tenant")
    spending_events: Mapped[list[TenantSpendingEvent]] = relationship(
        "TenantSpendingEvent",
        back_populates="document",
        cascade="all, delete-orphan",
    )

    # DocumentRelation relationships
    outgoing_relations: Mapped[list["DocumentRelation"]] = relationship(
        "DocumentRelation",
        foreign_keys="[DocumentRelation.source_document_id]",
        back_populates="source_document",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    incoming_relations: Mapped[list["DocumentRelation"]] = relationship(
        "DocumentRelation",
        foreign_keys="[DocumentRelation.target_document_id]",
        back_populates="target_document",
        cascade="all, delete-orphan",
        lazy="noload",
    )

    def get_related_document(self, relation_type: "DocumentType") -> "Document | None":
        """Get the first related target document of a given type."""
        for rel in self.outgoing_relations:
            if rel.relation_type == relation_type and not rel.is_deleted:
                return rel.target_document
        return None

    def get_related_documents(self, relation_type: "DocumentType") -> list["Document"]:
        """Get all related target documents of a given type."""
        return [
            rel.target_document
            for rel in self.outgoing_relations
            if rel.relation_type == relation_type and not rel.is_deleted
        ]

    def get_referencing_documents(
        self, relation_type: "DocumentType | None" = None
    ) -> list["Document"]:
        """Get all documents that reference this document (reverse lookup)."""
        return [
            rel.source_document
            for rel in self.incoming_relations
            if not rel.is_deleted
            and (relation_type is None or rel.relation_type == relation_type)
        ]

    __mapper_args__ = {
        "polymorphic_on": type,
        "with_polymorphic": "*",  # lets you query Document and get all subclasses
    }


class DocumentResource(Base):
    """SEO Document Resource model."""

    __tablename__ = "document_resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    resource_type: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        default={},
    )

    document: Mapped["Document"] = relationship("Document", back_populates="resources")


class DocumentRelation(Base):
    """Directed relationship between two documents.

    source_document_id: The document that HOLDS the relation (e.g., ContentOptimization)
    target_document_id: The document being REFERENCED (e.g., Brief)
    relation_type: The semantic type of the target document in this relationship
    """

    __tablename__ = "document_relations"

    __table_args__ = (
        UniqueConstraint(
            "source_document_id",
            "target_document_id",
            "relation_type",
            name="uq_document_relation_source_target_type",
        ),
        Index(
            "ix_document_relation_source_type",
            "source_document_id",
            "relation_type",
        ),
        Index(
            "ix_document_relation_target",
            "target_document_id",
        ),
        Index(
            "ix_document_relation_source_not_deleted",
            "source_document_id",
            "relation_type",
            postgresql_where=text("is_deleted = false"),
        ),
        CheckConstraint(
            "source_document_id != target_document_id",
            name="ck_document_relation_no_self_ref",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )
    relation_type: Mapped[DocumentType] = mapped_column(
        SQLAlchemyEnum(
            DocumentType,
            name="document_type",
            create_type=False,
        ),
        nullable=False,
    )
    metadata_: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True, default=None
    )

    # Relationships
    source_document: Mapped["Document"] = relationship(
        "Document",
        foreign_keys=[source_document_id],
        back_populates="outgoing_relations",
        lazy="noload",
    )
    target_document: Mapped["Document"] = relationship(
        "Document",
        foreign_keys=[target_document_id],
        back_populates="incoming_relations",
        lazy="joined",
    )


class Brief(Document):
    """SEO Brief model."""

    __tablename__ = "brief"
    __allow_unmapped__ = True  # Allow non-mapped attributes
    __mapper_args__ = {"polymorphic_identity": DocumentType.BRIEF}

    id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
        autoincrement=False,
    )
    priority: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )  # 1 (highest) to 5 (lowest)
    due_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Processing timestamps
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Metadata
    analysis_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )  # For flexible extension

    # User references
    assigned_to_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )

    # SERPAPI search context
    country: Mapped[CountryEnum] = mapped_column(
        SQLAlchemyEnum(CountryEnum, postgresql_enum=True),
        nullable=False,
        comment="Two-letter country code for SERPAPI search (e.g., DE, CZ, AU)",
    )
    language: Mapped[LanguageEnum] = mapped_column(
        SQLAlchemyEnum(LanguageEnum, postgresql_enum=True),
        nullable=False,
        comment="Two-letter language code for SERPAPI search (e.g., de, cs, en)",
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="briefs")
    tracked_pages: Mapped[list["TrackedPage"]] = relationship(
        "TrackedPage",
        primaryjoin="and_(foreign(TrackedPage.document_id) == Brief.id)",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    sections: Mapped[list["BriefSection"]] = relationship(
        "BriefSection", primaryjoin="foreign(BriefSection.document_id) == Brief.id"
    )
    keywords: Mapped[list["BriefKeyword"]] = relationship(
        "BriefKeyword", primaryjoin="foreign(BriefKeyword.document_id) == Brief.id"
    )
    assigned_to: Mapped["User"] = relationship(
        "User", back_populates="assigned_briefs", foreign_keys=[assigned_to_id]
    )
    serp_queries: Mapped[list["SerpQuery"]] = relationship(
        "SerpQuery",
        primaryjoin="foreign(SerpQuery.document_id) == Brief.id",
        cascade="all, delete-orphan",
    )
    competitors: Mapped[list["BriefCompetitor"]] = relationship(
        "BriefCompetitor",
        primaryjoin="foreign(BriefCompetitor.document_id) == Brief.id",
        cascade="all, delete-orphan",
    )
    @property
    def content_optimizations(self) -> list["ContentOptimization"]:
        """Get ContentOptimizations that reference this Brief via DocumentRelation."""
        return [
            cast("ContentOptimization", rel.source_document)
            for rel in self.incoming_relations
            if rel.relation_type == DocumentType.BRIEF
            and not rel.is_deleted
            and rel.source_document.type == DocumentType.CONTENT_OPTIMIZATION
        ]

    # Non-mapped attributes
    _url: ClassVar[str | None] = None

    async def get_url(self) -> str | None:
        """Get the URL from the first tracked page."""
        tracked_pages: list[TrackedPage] = await self.awaitable_attrs.tracked_pages
        if tracked_pages:
            return tracked_pages[0].main_url
        return None

    @property
    def tracked_page_url(self) -> str | None:
        """Get the URL of the first tracked page."""
        if self.tracked_pages:
            # If tracked_pages is already loaded, return the first page's URL
            return self.tracked_pages[0].main_url
        return None

    @property
    def primary_competitors(self) -> list["CompetitorPage"]:
        """Get primary competitors for this brief."""
        return [bc.competitor_page for bc in self.competitors if bc.is_primary]

    @property
    def secondary_competitors(self) -> list["CompetitorPage"]:
        """Get secondary competitors for this brief."""
        return [bc.competitor_page for bc in self.competitors if not bc.is_primary]

    async def add_competitor(
        self,
        competitor_page: "CompetitorPage",
        is_primary: bool = False,
        source: str = "manual",
    ) -> "BriefCompetitor":
        """Add a competitor to this brief."""
        from src.app.models.serp import BriefCompetitor

        # Get competitors asynchronously
        competitors = await self.awaitable_attrs.competitors

        # Check if competitor already exists using SQLAlchemy
        existing: BriefCompetitor | None = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page.id),
            None,
        )

        now = datetime.now(UTC)

        if existing:
            # Update existing competitor
            existing.is_primary = is_primary
            existing.last_seen = now
            existing.source = source

            existing_metadata = existing.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            existing.competitor_metadata = {
                **existing_metadata,
                "last_updated": now.isoformat(),
                "source": source,
                "rank_history": [
                    *rank_history,
                    (
                        {"rank": existing.latest_rank, "date": now.isoformat()}
                        if existing.latest_rank
                        else None
                    ),
                ],
            }
            return existing
        else:
            # Create new competitor relationship
            brief_competitor = BriefCompetitor(
                document=self,
                competitor_page=competitor_page,
                is_primary=is_primary,
                source=source,
                first_seen=now,
                last_seen=now,
                competitor_metadata={
                    "created_at": now.isoformat(),
                    "source": source,
                    "rank_history": [],
                },
            )
            competitors.append(brief_competitor)
            return brief_competitor

    async def update_competitor_rank(self, competitor_page_id: int, rank: int) -> None:
        """Update the latest rank for a competitor."""
        competitors = await self.awaitable_attrs.competitors
        competitor = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page_id),
            None,
        )
        if competitor:
            competitor.latest_rank = rank
            competitor.latest_serp_check = datetime.now(UTC)
            competitor.last_seen = datetime.now(UTC)

            existing_metadata = competitor.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            competitor.competitor_metadata = {
                **existing_metadata,
                "rank_history": [
                    *rank_history,
                    {"rank": rank, "date": datetime.now(UTC).isoformat()},
                ],
            }

    def __str__(self) -> str:
        return f"{self.title} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()


class ContentOptimization(Document):
    """Content optimization model."""

    __tablename__ = "content_optimization"
    __mapper_args__ = {"polymorphic_identity": DocumentType.CONTENT_OPTIMIZATION}

    id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
        autoincrement=False,
    )
    page_snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("page_snapshot.id"), index=True, nullable=True
    )

    meta_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    meta_description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    page_snapshot: Mapped["PageSnapshot"] = relationship(
        "PageSnapshot",
        back_populates="content_optimizations",
        lazy="selectin",
    )

    page_contents: Mapped[list["EditablePageContent"]] = relationship(
        "EditablePageContent",
        primaryjoin="foreign(EditablePageContent.document_id) == ContentOptimization.id",
    )

    @property
    def brief(self) -> "Brief | None":
        """Get the associated Brief through DocumentRelation."""
        doc = self.get_related_document(DocumentType.BRIEF)
        if doc and doc.type == DocumentType.BRIEF:
            return cast("Brief", doc)
        return None

    @property
    def brief_id(self) -> int | None:
        """Backward-compatible brief_id accessor via DocumentRelation."""
        brief = self.brief
        return brief.id if brief else None

    @property
    def tracked_page_url(self) -> str | None:
        """Get the URL of the tracked page associated with this content optimization."""
        if self.brief and self.brief.tracked_pages:
            return self.brief.tracked_pages[0].main_url
        elif self.page_snapshot and self.page_snapshot.tracked_page:
            return self.page_snapshot.tracked_page.main_url
        return None

    @property
    def brief_display(self) -> bool | None:
        """Get the display status from the associated brief."""
        if self.brief:
            return self.brief.display
        return None

    @property
    def country(self) -> str | None:
        """Get the country code from the associated document."""
        if self.brief:
            return self.brief.country
        return None

    @property
    def language(self) -> str | None:
        """Get the language code from the associated document."""
        if self.brief:
            return self.brief.language
        return None

    @property
    def focus_keyword(self) -> str | None:  # type: ignore
        """Get the focus keyword from the associated document."""
        return self.brief.focus_keyword if self.brief else None


class BriefSection(Base):
    """Section within a SEO Brief."""

    __tablename__ = "brief_sections"

    def __str__(self) -> str:
        return f"{self.name} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(
        String(100)
    )  # e.g., "overview", "performance", etc.
    content: Mapped[str] = mapped_column(Text)
    display: Mapped[bool] = mapped_column(default=True)
    template_id: Mapped[int | None] = mapped_column(
        ForeignKey("section_templates.id"), nullable=True
    )

    # Relationships
    document: Mapped[Document] = relationship(
        "Document", foreign_keys=[document_id], overlaps="sections"
    )
    template: Mapped["SectionTemplate"] = relationship(
        "SectionTemplate", back_populates="sections"
    )

    # Convenience property to access brief when document is a Brief
    @property
    def brief(self) -> "Brief | None":
        """Get the brief if the document is of type Brief."""
        doc = self.document
        if doc and doc.type == DocumentType.BRIEF:
            return cast("Brief", doc)
        return None


class PageSnapshot(Base):
    """Snapshot of a page's content at a point in time."""

    __tablename__ = "page_snapshot"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracked_pages.id"), nullable=True, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64))  # SHA-256
    raw_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    cleaned_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Analysis fields
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    markdown_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    analyzed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Analysis data
    content_analysis: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        default={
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

    # Relationships
    tracked_page: Mapped["TrackedPage"] = relationship(
        "TrackedPage", back_populates="snapshots", lazy="selectin"
    )
    headings: Mapped[list["SnapshotHeading"]] = relationship(
        "SnapshotHeading", back_populates="snapshot"
    )
    page_content: Mapped[list["PageContent"]] = relationship(
        "PageContent", back_populates="snapshot"
    )
    content_optimizations: Mapped[list["ContentOptimization"]] = relationship(
        "ContentOptimization",
        back_populates="page_snapshot",
        foreign_keys="[ContentOptimization.page_snapshot_id]",
    )

    @property
    def faq_count(self) -> int | None:
        """Get FAQ count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "faqs", "count"]
        )

    @property
    def image_count(self) -> int | None:
        """Get image count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "images", "count"]
        )

    @property
    def table_count(self) -> int | None:
        """Get table count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "tables", "count"]
        )

    @property
    def internal_link_count(self) -> int | None:
        """Get internal link count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "links", "internal_count"]
        )

    @property
    def external_link_count(self) -> int | None:
        """Get external link count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "links", "external_count"]
        )

    @property
    def cta_count(self) -> int | None:
        """Get CTA count from content analysis."""
        return get_nested(
            self.content_analysis or {}, ["content_elements", "ctas", "count"]
        )


class PageContent(Base):
    """Content of a page snapshot."""

    __tablename__ = "page_content"
    __table_args__ = (
        Index(
            "uix_page_content_snapshot_position_deleted",
            "snapshot_id",
            "position",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        CheckConstraint(
            "(target_type IS NULL AND target_id IS NULL) OR (target_type IS NOT NULL AND target_id IS NOT NULL)",
            name="ck_page_content_target_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("page_snapshot.id"), index=True)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    target_type = mapped_column(String(50), nullable=True)
    target_id = mapped_column(Integer, nullable=True)

    # Relationships
    snapshot: Mapped[PageSnapshot] = relationship(
        "PageSnapshot", back_populates="page_content"
    )
    target = generic_relationship(target_type, target_id)


class EditablePageContent(Base):
    """Content of a page snapshot."""

    __tablename__ = "editable_page_content"
    __table_args__ = (
        Index(
            "uix_editable_page_content_document_position_deleted",
            "document_id",
            "position",
            unique=True,
            postgresql_where=text("is_deleted = false"),
        ),
        CheckConstraint(
            "(target_type IS NULL AND target_id IS NULL) OR (target_type IS NOT NULL AND target_id IS NOT NULL)",
            name="ck_editable_page_content_target_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), index=True, nullable=False
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    position: Mapped[str] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    target_type = mapped_column(String(50), nullable=True)
    target_id = mapped_column(Integer, nullable=True)

    # Relationships
    document: Mapped[Document] = relationship(
        "Document", foreign_keys=[document_id], overlaps="page_contents"
    )

    # Convenience property to access Content Optimization when document is a Content Optimization
    @property
    def content_optimization(self) -> "ContentOptimization | None":
        """Get the ContentOptimization if the document is of type ContentOptimization."""
        doc = self.document
        if doc and doc.type == DocumentType.CONTENT_OPTIMIZATION:
            return cast("ContentOptimization", doc)
        return None

    target = generic_relationship(target_type, target_id)


class SnapshotHeading(Base):
    """Heading within a page snapshot."""

    __tablename__ = "snapshot_heading"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("page_snapshot.id"), index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)  # h1=1, h2=2, etc.
    text: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer)  # Order in document

    # Relationships
    snapshot: Mapped[PageSnapshot] = relationship(
        "PageSnapshot", back_populates="headings"
    )
    placements: Mapped[list["Placement"]] = relationship(
        "Placement", back_populates="heading"
    )


class Keyword(Base):
    """Global keyword library."""

    __tablename__ = "keyword"
    __table_args__ = (
        UniqueConstraint("keyword_text", "language", name="uq_keyword_text_language"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    keyword_text: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str] = mapped_column(String(5))  # Using LanguageEnum values
    volume: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kd: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Keyword Difficulty
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    intent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    suggested: Mapped[bool] = mapped_column(default=False)
    ai_suggested: Mapped[bool] = mapped_column(default=False)
    competitor_usage: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    # Relationships
    brief_keywords: Mapped[list["BriefKeyword"]] = relationship(
        "BriefKeyword", back_populates="keyword"
    )
    placements: Mapped[list["Placement"]] = relationship(
        "Placement", back_populates="keyword"
    )


class BriefKeyword(Base):
    """Keywords associated with a document (brief)."""

    __tablename__ = "brief_keyword"
    __table_args__ = (
        UniqueConstraint("document_id", "keyword_id", name="uq_document_keyword"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id"), index=True, nullable=False
    )
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keyword.id"), index=True)
    volume: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kd: Mapped[int | None] = mapped_column(Integer, nullable=True)  # Keyword Difficulty
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rankability_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    opportunity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    strategic_fit_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    cosine_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    intent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    suggested: Mapped[bool] = mapped_column(default=False)
    ai_suggested: Mapped[bool] = mapped_column(default=False)
    competitor_usage: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )  # e.g., "semrush", "tracked_page", "competitor"
    status: Mapped[str] = mapped_column(String(30), default="completed")

    # Relationships
    document: Mapped[Document] = relationship(
        "Document", foreign_keys=[document_id], overlaps="keywords"
    )
    keyword: Mapped[Keyword] = relationship(
        "Keyword", back_populates="brief_keywords", lazy="selectin"
    )
    placements: Mapped[list["Placement"]] = relationship(
        "Placement", back_populates="brief_keyword"
    )

    # Convenience property to access brief when document is a Brief
    @property
    def brief(self) -> "Brief | None":
        """Get the brief if the document is of type Brief."""
        doc = self.document
        if doc and doc.type == DocumentType.BRIEF:
            return cast("Brief", doc)
        return None


class Placement(Base):
    """Keyword placement suggestion."""

    __tablename__ = "placement"

    id: Mapped[int] = mapped_column(primary_key=True)
    brief_keyword_id: Mapped[int] = mapped_column(
        ForeignKey("brief_keyword.id"), index=True
    )
    snapshot_heading_id: Mapped[int] = mapped_column(
        ForeignKey("snapshot_heading.id"), index=True
    )
    manual: Mapped[bool] = mapped_column(default=False)
    tracked_page_id: Mapped[int] = mapped_column(
        ForeignKey("tracked_pages.id"), nullable=False
    )
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keyword.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    brief_keyword: Mapped[BriefKeyword] = relationship(
        "BriefKeyword", back_populates="placements"
    )
    heading: Mapped[SnapshotHeading] = relationship(
        "SnapshotHeading", back_populates="placements"
    )
    tracked_page: Mapped["TrackedPage"] = relationship(
        "TrackedPage", back_populates="placements"
    )
    keyword: Mapped[Keyword] = relationship("Keyword", back_populates="placements")


class PerformanceMetrics(Base):
    """Performance metrics for a tracked page."""

    __tablename__ = "performance_metrics"
    __table_args__ = (
        UniqueConstraint(
            "tracked_page_id", "date", name="uq_performance_metrics_page_date"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[int] = mapped_column(
        ForeignKey("tracked_pages.id"), nullable=False
    )
    date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False)
    ctr: Mapped[float] = mapped_column(Float, nullable=False)
    position: Mapped[float] = mapped_column(Float, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(
        JSONB
    )  # Store analytics data in JSON format
    insights: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(
        String(50)
    )  # e.g., "google_analytics", "gsc", "custom"

    # AI-generated insights about these performance metrics
    ai_insights: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        default=None,
        comment="Store an AI-generated summary of these performance metrics, e.g., { language: 'en', summary: '...', analysis: {...} }",
    )

    # Relationships
    tracked_page: Mapped["TrackedPage"] = relationship(
        "TrackedPage", back_populates="performance_metrics"
    )


class SectionTemplate(Base):
    """Template for brief sections."""

    __tablename__ = "section_templates"
    __table_args__ = (
        UniqueConstraint(
            "section_type", "language", name="uix_section_template_type_lang"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    section_type: Mapped[str] = mapped_column(String(50), nullable=False)
    language: Mapped[LanguageEnum] = mapped_column(
        SQLAlchemyEnum(LanguageEnum, postgresql_enum=True), nullable=False
    )
    default_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Relationships
    sections: Mapped[list[BriefSection]] = relationship(
        "BriefSection", back_populates="template"
    )

    def __str__(self) -> str:
        return f"{self.section_type} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()


class KeywordAnalysis(Document):
    """Keyword analysis model - standalone document for keyword research and analysis."""

    __tablename__ = "keyword_analysis"
    __mapper_args__ = {"polymorphic_identity": DocumentType.KEYWORD_ANALYSIS}

    id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
        autoincrement=False,
    )

    # SERPAPI search context - optional for standalone analysis
    country: Mapped[CountryEnum | None] = mapped_column(
        SQLAlchemyEnum(CountryEnum, postgresql_enum=True),
        nullable=True,
        comment="Two-letter country code for SERPAPI search (e.g., DE, CZ, AU)",
    )
    language: Mapped[LanguageEnum | None] = mapped_column(
        SQLAlchemyEnum(LanguageEnum, postgresql_enum=True),
        nullable=True,
        comment="Two-letter language code for SERPAPI search (e.g., de, cs, en)",
    )

    # Analysis metadata
    analysis_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    serp_queries: Mapped[list["SerpQuery"]] = relationship(
        "SerpQuery",
        primaryjoin="foreign(SerpQuery.document_id) == KeywordAnalysis.id",
        cascade="all, delete-orphan",
    )
    competitors: Mapped[list["BriefCompetitor"]] = relationship(
        "BriefCompetitor",
        primaryjoin="foreign(BriefCompetitor.document_id) == KeywordAnalysis.id",
        cascade="all, delete-orphan",
    )

    async def add_competitor(
        self,
        competitor_page: "CompetitorPage",
        is_primary: bool = False,
        source: str = "manual",
    ) -> "BriefCompetitor":
        """Add a competitor to this brief."""
        from src.app.models.serp import BriefCompetitor

        # Get competitors asynchronously
        competitors = await self.awaitable_attrs.competitors

        # Check if competitor already exists using SQLAlchemy
        existing: BriefCompetitor | None = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page.id),
            None,
        )

        now = datetime.now(UTC)

        if existing:
            # Update existing competitor
            existing.is_primary = is_primary
            existing.last_seen = now
            existing.source = source

            existing_metadata = existing.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            existing.competitor_metadata = {
                **existing_metadata,
                "last_updated": now.isoformat(),
                "source": source,
                "rank_history": [
                    *rank_history,
                    (
                        {"rank": existing.latest_rank, "date": now.isoformat()}
                        if existing.latest_rank
                        else None
                    ),
                ],
            }
            return existing
        else:
            # Create new competitor relationship
            brief_competitor = BriefCompetitor(
                document=self,
                competitor_page=competitor_page,
                is_primary=is_primary,
                source=source,
                first_seen=now,
                last_seen=now,
                competitor_metadata={
                    "created_at": now.isoformat(),
                    "source": source,
                    "rank_history": [],
                },
            )
            competitors.append(brief_competitor)
            return brief_competitor

    async def update_competitor_rank(self, competitor_page_id: int, rank: int) -> None:
        """Update the latest rank for a competitor."""
        competitors = await self.awaitable_attrs.competitors
        competitor = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page_id),
            None,
        )
        if competitor:
            competitor.latest_rank = rank
            competitor.latest_serp_check = datetime.now(UTC)
            competitor.last_seen = datetime.now(UTC)

            existing_metadata = competitor.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            competitor.competitor_metadata = {
                **existing_metadata,
                "rank_history": [
                    *rank_history,
                    {"rank": rank, "date": datetime.now(UTC).isoformat()},
                ],
            }

    def __str__(self) -> str:
        return f"Keyword Analysis: {self.title} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()


class CompetitorAnalysis(Document):
    """Competitor analysis model - standalone document for competitor research and analysis."""

    __tablename__ = "competitor_analysis"
    __mapper_args__ = {"polymorphic_identity": DocumentType.COMPETITOR_ANALYSIS}

    id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
        autoincrement=False,
    )

    # SERPAPI search context - optional for standalone analysis
    country: Mapped[CountryEnum | None] = mapped_column(
        SQLAlchemyEnum(CountryEnum, postgresql_enum=True),
        nullable=True,
        comment="Two-letter country code for SERPAPI search (e.g., DE, CZ, AU)",
    )
    language: Mapped[LanguageEnum | None] = mapped_column(
        SQLAlchemyEnum(LanguageEnum, postgresql_enum=True),
        nullable=True,
        comment="Two-letter language code for SERPAPI search (e.g., de, cs, en)",
    )

    # Analysis metadata
    analysis_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    competitors: Mapped[list["BriefCompetitor"]] = relationship(
        "BriefCompetitor",
        primaryjoin="foreign(BriefCompetitor.document_id) == CompetitorAnalysis.id",
        cascade="all, delete-orphan",
    )

    async def add_competitor(
        self,
        competitor_page: "CompetitorPage",
        is_primary: bool = False,
        source: str = "manual",
    ) -> "BriefCompetitor":
        """Add a competitor to this brief."""
        from src.app.models.serp import BriefCompetitor

        # Get competitors asynchronously
        competitors = await self.awaitable_attrs.competitors

        # Check if competitor already exists using SQLAlchemy
        existing: BriefCompetitor | None = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page.id),
            None,
        )

        now = datetime.now(UTC)

        if existing:
            # Update existing competitor
            existing.is_primary = is_primary
            existing.last_seen = now
            existing.source = source

            existing_metadata = existing.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            existing.competitor_metadata = {
                **existing_metadata,
                "last_updated": now.isoformat(),
                "source": source,
                "rank_history": [
                    *rank_history,
                    (
                        {"rank": existing.latest_rank, "date": now.isoformat()}
                        if existing.latest_rank
                        else None
                    ),
                ],
            }
            return existing
        else:
            # Create new competitor relationship
            brief_competitor = BriefCompetitor(
                document=self,
                competitor_page=competitor_page,
                is_primary=is_primary,
                source=source,
                first_seen=now,
                last_seen=now,
                competitor_metadata={
                    "created_at": now.isoformat(),
                    "source": source,
                    "rank_history": [],
                },
            )
            competitors.append(brief_competitor)
            return brief_competitor

    async def update_competitor_rank(self, competitor_page_id: int, rank: int) -> None:
        """Update the latest rank for a competitor."""
        competitors = await self.awaitable_attrs.competitors
        competitor = next(
            (bc for bc in competitors if bc.competitor_page_id == competitor_page_id),
            None,
        )
        if competitor:
            competitor.latest_rank = rank
            competitor.latest_serp_check = datetime.now(UTC)
            competitor.last_seen = datetime.now(UTC)

            existing_metadata = competitor.competitor_metadata or {}
            rank_history: list[dict[str, Any]] = get_nested(
                existing_metadata, ["rank_history"], []
            )

            competitor.competitor_metadata = {
                **existing_metadata,
                "rank_history": [
                    *rank_history,
                    {"rank": rank, "date": datetime.now(UTC).isoformat()},
                ],
            }

    def __str__(self) -> str:
        return f"Competitor Analysis: {self.title} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
