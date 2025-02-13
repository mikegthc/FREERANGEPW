"""SEO models."""
from datetime import UTC, datetime
from typing import List, Optional, Dict, Any

from sqlalchemy import DateTime, ForeignKey, String, Text, JSON, Integer, Float, Enum as SQLAlchemyEnum, Boolean
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db.base_model import UserTrackedBase, Base
from .enums import TenantRole, PageType, PageStatus, LanguageEnum
from .tenant_user import TenantUser
from .tenant import Tenant  # Import the Tenant model
from .project import Project  # Import the Project model
from .tracked_page import TrackedPage  # Import the TrackedPage model


class Brief(UserTrackedBase):
    """SEO Brief model."""

    __tablename__ = "brief"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft, in_progress, completed, archived
    priority: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 1 (highest) to 5 (lowest)
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    focus_keyword: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Metadata
    brief_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)  # For flexible extension
    
    # User references
    assigned_to_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)

    # Relationships
    project = relationship("Project", back_populates="briefs")
    tracked_pages = relationship("TrackedPage", back_populates="brief")
    sections = relationship("BriefSection", back_populates="brief")
    keywords = relationship("BriefKeyword", back_populates="brief")
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    serp_queries = relationship("SerpQuery", back_populates="brief")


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


class SerpQuery(Base):
    """SERP Query model."""
    __tablename__ = "serp_query"

    id: Mapped[int] = mapped_column(primary_key=True)
    query: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(255), nullable=True)
    language: Mapped[str] = mapped_column(String(10), nullable=True)
    device: Mapped[str] = mapped_column(String(50), nullable=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("brief.id"), index=True)

    # Relationships
    brief = relationship("Brief", back_populates="serp_queries")
    entries = relationship("SerpEntry", back_populates="query")


class SerpEntry(Base):
    """Individual SERP result."""

    __tablename__ = "serp_entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    serp_query_id: Mapped[int] = mapped_column(ForeignKey("serp_query.id"), index=True)
    rank: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255))
    snippet: Mapped[str] = mapped_column(Text)

    # Relationships
    query = relationship("SerpQuery", back_populates="entries")


class PageSnapshot(Base):
    """Snapshot of a page's content at a point in time."""

    __tablename__ = "page_snapshot"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tracked_pages.id"), nullable=True, index=True
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64))  # SHA-256
    raw_html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    page_metadata: Mapped[Dict[str, Any]] = mapped_column(JSONB)
    scraped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Relationships
    tracked_page = relationship("TrackedPage", back_populates="snapshots")
    headings = relationship("SnapshotHeading", back_populates="snapshot")


class SnapshotHeading(Base):
    """Heading within a page snapshot."""

    __tablename__ = "snapshot_heading"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("page_snapshot.id"), index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False)  # h1=1, h2=2, etc.
    text: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer)  # Order in document

    # Relationships
    snapshot = relationship("PageSnapshot", back_populates="headings")
    placements = relationship("Placement", back_populates="heading")


class Keyword(Base):
    """Global keyword library."""

    __tablename__ = "keyword"

    id: Mapped[int] = mapped_column(primary_key=True)
    keyword_text: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    language: Mapped[str] = mapped_column(String(5))  # Using LanguageEnum values
    volume: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    kd: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # Keyword Difficulty
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    suggested: Mapped[bool] = mapped_column(default=False)
    ai_suggested: Mapped[bool] = mapped_column(default=False)
    competitor_usage: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    
    # Relationships
    brief_keywords = relationship("BriefKeyword", back_populates="keyword")
    placements = relationship("Placement", back_populates="keyword")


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
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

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
    tracked_page_id: Mapped[int] = mapped_column(ForeignKey("tracked_pages.id"), nullable=False)
    keyword_id: Mapped[int] = mapped_column(ForeignKey("keyword.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    # Relationships
    brief_keyword = relationship("BriefKeyword", back_populates="placements")
    heading = relationship("SnapshotHeading", back_populates="placements")
    tracked_page = relationship("TrackedPage", back_populates="placements")
    keyword = relationship("Keyword", back_populates="placements")


class PerformanceMetrics(Base):
    """Performance metrics for a tracked page."""

    __tablename__ = "performance_metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    tracked_page_id: Mapped[int] = mapped_column(ForeignKey("tracked_pages.id"), nullable=False)
    date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    impressions: Mapped[int] = mapped_column(Integer, nullable=False)
    clicks: Mapped[int] = mapped_column(Integer, nullable=False)
    ctr: Mapped[float] = mapped_column(Integer, nullable=False)
    position: Mapped[float] = mapped_column(Integer, nullable=False)
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSONB)  # Store analytics data in JSON format
    insights: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50))  # e.g., "google_analytics", "gsc", "custom"

    # Relationships
    tracked_page = relationship("TrackedPage", back_populates="performance_metrics")
