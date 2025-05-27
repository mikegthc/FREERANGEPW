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
    title = Column(String, nullable=True)
    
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
    
    # AI-generated insights about this competitor in relation to the brief
    ai_insights: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON, 
        nullable=True, 
        default=None,
        comment="Store competitor-specific AI insights, e.g., { language: 'en', summary: '...', analysis: {...} }"
    )
    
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
    
    # Analysis data in JSON format
    content_analysis = Column(JSON, nullable=True, default={
        'version': '1.0',
        'analyzed_at': None,
        'structured_data': {
            'schemas_found': [],
            'by_type': {},
            'counts': {
                'json_ld': 0,
                'microdata': 0,
                'rdfa': 0,
                'opengraph': 0
            },
            'summary': {
                'total_schemas': 0,
                'schema_types': [],
                'implementation_counts': {}
            }
        },
        'content_elements': {
            'faqs': {
                'count': 0,
                'items': [],
                'has_schema_markup': False
            },
            'images': {
                'count': 0,
                'with_alt': 0,
                'details': []
            },
            'tables': {
                'count': 0,
                'with_headers': 0,
                'details': []
            },
            'links': {
                'internal_count': 0,
                'external_count': 0,
                'internal_links': [],
                'external_links': []
            },
            'ctas': {
                'count': 0,
                'items': [],
                'by_section': {}
            }
        },
        'seo_metrics': {
            'text_html_ratio': None,
            'word_count': None,
            'heading_structure': {
                'h1_count': 0,
                'h2_count': 0,
                'h3_count': 0,
                'h4_count': 0,
                'h5_count': 0,
                'h6_count': 0
            },
            'keyword_density': {},
            'meta_tags': {
                'title': None,
                'description': None,
                'robots': None,
                'canonical': None
            }
        },
        'performance_metrics': {
            'load_time': None,
            'page_size': None,
            'resource_counts': {
                'scripts': 0,
                'stylesheets': 0,
                'images': 0,
                'fonts': 0
            }
        }
    })
    analysis_status = Column(String, nullable=True, default="pending")
    analyzed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    competitor_page = relationship("CompetitorPage", back_populates="snapshots")
    headings = relationship("CompetitorHeading", back_populates="competitor_snapshot", cascade="all, delete-orphan")
    snapshot_keywords = relationship("CompetitorSnapshotKeyword", back_populates="competitor_snapshot", cascade="all, delete-orphan")

    @property
    def faq_count(self) -> Optional[int]:
        """Get FAQ count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('faqs', {}).get('count') if self.content_analysis else None

    @property
    def image_count(self) -> Optional[int]:
        """Get image count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('images', {}).get('count') if self.content_analysis else None

    @property
    def table_count(self) -> Optional[int]:
        """Get table count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('tables', {}).get('count') if self.content_analysis else None

    @property
    def internal_link_count(self) -> Optional[int]:
        """Get internal link count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('links', {}).get('internal_count') if self.content_analysis else None

    @property
    def external_link_count(self) -> Optional[int]:
        """Get external link count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('links', {}).get('external_count') if self.content_analysis else None

    @property
    def cta_count(self) -> Optional[int]:
        """Get CTA count from content analysis."""
        return self.content_analysis.get('content_elements', {}).get('ctas', {}).get('count') if self.content_analysis else None

class CompetitorHeading(Base):
    __tablename__ = "competitor_headings"
    __table_args__ = {'extend_existing': True}
    
    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    competitor_snapshot_id: Mapped[int] = mapped_column(ForeignKey("competitor_snapshots.id"), nullable=False)
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Relationships
    competitor_snapshot = relationship("CompetitorSnapshot", back_populates="headings")

class CompetitorSnapshotKeyword(Base):
    __tablename__ = "competitor_snapshot_keywords"
    __table_args__ = (
        UniqueConstraint('competitor_snapshot_id', 'keyword_id', name='uq_competitor_snapshot_keyword'),
        {'extend_existing': True}
    )
    
    id = Column(Integer, primary_key=True, index=True)
    competitor_snapshot_id = Column(Integer, ForeignKey("competitor_snapshots.id"), nullable=False)
    keyword_id = Column(Integer, ForeignKey("keyword.id"), nullable=False)
    coverage_score = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    is_deleted = Column(Boolean, default=False)
    
    # Relationships
    competitor_snapshot = relationship("CompetitorSnapshot", back_populates="snapshot_keywords")
    keyword = relationship("Keyword", backref="competitor_snapshots")
