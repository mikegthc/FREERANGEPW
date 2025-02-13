from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, JSON, Float
from sqlalchemy.orm import relationship
from app.core.db.base_model import Base

class Brief(Base):
    __tablename__ = "briefs"
    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    focus_keyword_id = Column(Integer, ForeignKey("keywords.id"), nullable=False)
    title = Column(String, nullable=False)
    status = Column(String, nullable=False)
    priority = Column(Integer, nullable=False)
    due_date = Column(DateTime, nullable=True)
    brief_metadata = Column(JSON, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    focus_keyword = relationship("Keyword", back_populates="briefs_as_focus", foreign_keys=[focus_keyword_id])
    supporting_keywords = relationship("BriefKeyword", back_populates="brief", cascade="all, delete-orphan")
    tracked_pages = relationship("TrackedPage", back_populates="brief", cascade="all, delete-orphan")
    serp_queries = relationship("SerpQuery", back_populates="brief", cascade="all, delete-orphan")
    project = relationship("Project", back_populates="briefs")

class BriefKeyword(Base):
    __tablename__ = "brief_keywords"
    id = Column(Integer, primary_key=True, index=True)
    brief_id = Column(Integer, ForeignKey("briefs.id"), nullable=False)
    keyword_id = Column(Integer, ForeignKey("keywords.id"), nullable=False)
    volume = Column(Integer, nullable=True)
    kd = Column(Integer, nullable=True)
    score = Column(Float, nullable=True)
    is_primary = Column(Boolean, default=False)

    brief = relationship("Brief", back_populates="supporting_keywords")
    keyword = relationship("Keyword")
