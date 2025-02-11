from datetime import UTC, datetime
from enum import Enum
from typing import List, Optional, Dict, Any

from sqlalchemy import DateTime, ForeignKey, String, Text, JSON, Integer, Float
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.database import Base
from .user import tenant_user


class LanguageEnum(str, Enum):
    """ISO 639-1 language codes for commonly used languages in Allianz"""
    EN = "en"
    DE = "de"
    FR = "fr"
    IT = "it"
    ES = "es"
    # Add more as needed


class PageStatusEnum(str, Enum):
    """Status options for tracked pages"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    DRAFT = "draft"
    ARCHIVED = "archived"


class TenantRole(str, Enum):
    """User roles within a tenant"""
    ADMIN = "admin"  # Can manage tenant settings, projects, and users
    MANAGER = "manager"  # Can manage projects and pages
    MEMBER = "member"  # Can view and create briefs
    VIEWER = "viewer"  # Read-only access


class Tenant(Base):
    """Represents an Operating Entity (OE) within Allianz"""
    __tablename__ = "tenant"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    projects: Mapped[List["Project"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    users: Mapped[List["User"]] = relationship(
        "User",
        secondary=tenant_user,
        back_populates="tenants",
        lazy="selectin"  # Eager loading for better performance
    )


class Project(Base):
    """Groups related pages within a tenant"""
    __tablename__ = "project"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="projects")
    tracked_pages: Mapped[List["TrackedPage"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class TrackedPage(Base):
    """Individual pages being tracked for SEO optimization"""
    __tablename__ = "tracked_page"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), index=True)
    main_url: Mapped[str] = mapped_column(String(2048), index=True)  # Max URL length
    language: Mapped[str] = mapped_column(String(5))  # Using LanguageEnum values
    status: Mapped[str] = mapped_column(String(20), default=PageStatusEnum.DRAFT.value)
    
    # KPI metrics stored as JSON for flexibility
    kpi_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    project: Mapped["Project"] = relationship(back_populates="tracked_pages")
    briefs: Mapped[List["Brief"]] = relationship(back_populates="tracked_page", cascade="all, delete-orphan")


class Brief(Base):
    """SEO Brief model."""

    __tablename__ = "brief"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[int] = mapped_column(ForeignKey("tracked_page.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))

    # Relationships
    tracked_page = relationship("TrackedPage", back_populates="briefs")
    sections = relationship("BriefSection", back_populates="brief")
    keywords = relationship("BriefKeyword", back_populates="brief")
    comments = relationship(
        "Comment",
        primaryjoin="and_(Comment.target_type=='brief', Comment.target_id==Brief.id)",
        back_populates="brief",
    )


class BriefSection(Base):
    """Section within a SEO Brief."""

    __tablename__ = "brief_section"

    id: Mapped[int] = mapped_column(primary_key=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("brief.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(Text)
    display: Mapped[bool] = mapped_column(default=True)

    # Relationships
    brief = relationship("Brief", back_populates="sections")
    comments = relationship(
        "Comment",
        primaryjoin="and_(Comment.target_type=='section', "
        "Comment.target_id==BriefSection.id)",
        back_populates="section",
    )


class Comment(Base):
    """Polymorphic comment model."""

    __tablename__ = "comment"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(50))  # 'brief', 'section', etc.
    target_id: Mapped[int] = mapped_column(Integer, index=True)
    text: Mapped[str] = mapped_column(Text)

    # Relationships
    user = relationship("User", back_populates="comments")
    brief = relationship(
        "Brief",
        primaryjoin="and_(Comment.target_type=='brief', "
        "Comment.target_id==Brief.id)",
        back_populates="comments",
    )
    section = relationship(
        "BriefSection",
        primaryjoin="and_(Comment.target_type=='section', "
        "Comment.target_id==BriefSection.id)",
        back_populates="comments",
    )
    tracked_page = relationship(
        "TrackedPage",
        primaryjoin="and_(Comment.target_type=='tracked_page', "
        "Comment.target_id==TrackedPage.id)",
        back_populates="comments",
    )


class SerpQuery(Base):
    """SERP query record."""

    __tablename__ = "serp_query"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), index=True)
    search_engine: Mapped[str] = mapped_column(String(50))
    query: Mapped[str] = mapped_column(String(500))
    location: Mapped[str] = mapped_column(String(100))
    competitor_count: Mapped[int] = mapped_column(Integer)
    scraped_at: Mapped[datetime] = mapped_column()

    # Relationships
    project = relationship("Project", back_populates="serp_queries")
    entries = relationship("SerpEntry", back_populates="query")


class SerpEntry(Base):
    """Individual SERP result."""

    __tablename__ = "serp_entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    serp_query_id: Mapped[int] = mapped_column(ForeignKey("serp_query.id"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(String(2048))
    domain: Mapped[str] = mapped_column(String(255))
    snippet: Mapped[str] = mapped_column(Text)

    # Relationships
    query = relationship("SerpQuery", back_populates="entries")


class PageSnapshot(Base):
    """Snapshot of a page's content at a point in time."""

    __tablename__ = "page_snapshot"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tracked_page.id"), nullable=True, index=True
    )
    url: Mapped[str] = mapped_column(String(2048))
    content_hash: Mapped[str] = mapped_column(String(64))  # SHA-256
    raw_html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    page_metadata: Mapped[Dict[str, Any]] = mapped_column(JSONB)
    scraped_at: Mapped[datetime] = mapped_column()

    # Relationships
    tracked_page = relationship("TrackedPage", back_populates="snapshots")
    headings = relationship("SnapshotHeading", back_populates="snapshot")


class SnapshotHeading(Base):
    """Heading within a page snapshot."""

    __tablename__ = "snapshot_heading"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("page_snapshot.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)  # h1=1, h2=2, etc.
    text: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)  # Order in document

    # Relationships
    snapshot = relationship("PageSnapshot", back_populates="headings")
    placements = relationship("Placement", back_populates="heading")


class Keyword(Base):
    """Global keyword library."""

    __tablename__ = "keyword"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tenant.id"), nullable=True, index=True
    )
    keyword_text: Mapped[str] = mapped_column(String(500))

    # Relationships
    tenant = relationship("Tenant", back_populates="keywords")
    brief_keywords = relationship("BriefKeyword", back_populates="keyword")


class BriefKeyword(Base):
    """Keywords associated with a brief."""

    __tablename__ = "brief_keyword"

    id: Mapped[int] = mapped_column(primary_key=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("brief.id"), index=True)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keyword.id"), index=True)
    volume: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kd: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # Keyword Difficulty
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    suggested: Mapped[bool] = mapped_column(default=False)
    ai_suggested: Mapped[bool] = mapped_column(default=False)
    competitor_usage: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    # Relationships
    brief = relationship("Brief", back_populates="keywords")
    keyword = relationship("Keyword", back_populates="brief_keywords")
    placements = relationship("Placement", back_populates="brief_keyword")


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

    # Relationships
    brief_keyword = relationship("BriefKeyword", back_populates="placements")
    heading = relationship("SnapshotHeading", back_populates="placements")


class PerformanceMetrics(Base):
    """Performance metrics for a tracked page."""

    __tablename__ = "performance_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[int] = mapped_column(
        ForeignKey("tracked_page.id"), index=True
    )
    timeframe_start: Mapped[datetime] = mapped_column()
    timeframe_end: Mapped[datetime] = mapped_column()
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSONB)
    insights: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    tracked_page = relationship("TrackedPage", back_populates="performance_metrics") 