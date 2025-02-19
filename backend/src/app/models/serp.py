from sqlalchemy import Column, Integer, String, ForeignKey, Boolean, DateTime, Text, JSON, Float, UniqueConstraint
from sqlalchemy.orm import relationship, Mapped, mapped_column
from ..core.db.base_model import Base
from typing import Optional, Dict, Any
from datetime import datetime, UTC

class SerpQuery(Base):
    __tablename__ = "serp_query"
    __table_args__ = {'extend_existing': True}
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    brief_id: Mapped[int] = mapped_column(Integer, ForeignKey("brief.id"), nullable=False)
    query = Column(String, nullable=False)
    location = Column(String, nullable=False)
    language = Column(String, nullable=False)
    device = Column(String, nullable=False)
    
    # Relationships
    brief = relationship("Brief", back_populates="serp_queries", foreign_keys=[brief_id])
    serp_entries = relationship("SerpEntry", back_populates="serp_query", cascade="all, delete-orphan")

class SerpEntry(Base):
    __tablename__ = "serp_entry"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    serp_query_id = Column(Integer, ForeignKey("serp_query.id"), nullable=False)
    competitor_page_id = Column(Integer, ForeignKey("competitor_pages.id"), nullable=True)
    rank = Column(Integer, nullable=False)
    url = Column(String, nullable=False)
    domain = Column(String, nullable=False)
    snippet = Column(Text, nullable=True)
    
    # Relationships
    serp_query = relationship("SerpQuery", back_populates="serp_entries")
    competitor_page = relationship("CompetitorPage", back_populates="serp_entries")

class BriefCompetitor(Base):
    """Model for tracking competitors associated with briefs."""
    
    __tablename__ = "brief_competitors"
    __table_args__ = (
        UniqueConstraint('brief_id', 'competitor_page_id', name='uq_brief_competitor'),
        {'extend_existing': True}
    )
    
    id: Mapped[int] = mapped_column(primary_key=True)
    brief_id: Mapped[int] = mapped_column(ForeignKey("brief.id"), nullable=False)
    competitor_page_id: Mapped[int] = mapped_column(ForeignKey("competitor_pages.id"), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default="serp")  # 'serp', 'manual', 'suggested'
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    latest_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latest_serp_check: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    competitor_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    
    # Relationships
    brief = relationship("Brief", back_populates="competitors")
    competitor_page = relationship("CompetitorPage", back_populates="briefs")

class CompetitorPage(Base):
    """Model for competitor pages found in SERP results."""

    __tablename__ = "competitor_pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    page_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    
    # Relationships
    serp_entries = relationship("SerpEntry", back_populates="competitor_page")
    snapshots = relationship("CompetitorSnapshot", back_populates="competitor_page", cascade="all, delete-orphan")
    briefs = relationship("BriefCompetitor", back_populates="competitor_page", cascade="all, delete-orphan")

class CompetitorSnapshot(Base):
    __tablename__ = "competitor_snapshots"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    competitor_page_id = Column(Integer, ForeignKey("competitor_pages.id"), nullable=False)
    scraped_at = Column(DateTime(timezone=True), nullable=False)
    raw_html = Column(Text, nullable=False)
    markdown_content = Column(Text, nullable=True)
    page_metadata = Column(JSON, nullable=True)
    content_hash = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
    is_deleted = Column(Boolean, default=False)
    
    # Relationships
    competitor_page = relationship("CompetitorPage", back_populates="snapshots")
    headings = relationship("CompetitorHeading", back_populates="competitor_snapshot", cascade="all, delete-orphan")
    snapshot_keywords = relationship("CompetitorSnapshotKeyword", back_populates="competitor_snapshot", cascade="all, delete-orphan")

class CompetitorHeading(Base):
    __tablename__ = "competitor_headings"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    competitor_snapshot_id = Column(Integer, ForeignKey("competitor_snapshots.id"), nullable=False)
    level = Column(Integer, nullable=False)
    text = Column(String, nullable=False)
    position = Column(Integer, nullable=False)
    
    # Relationships
    competitor_snapshot = relationship("CompetitorSnapshot", back_populates="headings")

class CompetitorSnapshotKeyword(Base):
    __tablename__ = "competitor_snapshot_keywords"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    competitor_snapshot_id = Column(Integer, ForeignKey("competitor_snapshots.id"), nullable=False)
    keyword_id = Column(Integer, ForeignKey("keyword.id"), nullable=False)
    coverage_score = Column(Float, nullable=False)
    
    # Relationships
    competitor_snapshot = relationship("CompetitorSnapshot", back_populates="snapshot_keywords")
    keyword = relationship("Keyword", backref="competitor_snapshots")
