from sqlalchemy import Column, Integer, String, Boolean, JSON, Float
from sqlalchemy.orm import relationship
from src.app.core.db.base_model import Base

class Keyword(Base):
    __tablename__ = "keywords"
    id = Column(Integer, primary_key=True, index=True)
    keyword_text = Column(String, nullable=False)
    language = Column(String, nullable=False)
    volume = Column(Integer, nullable=True)
    kd = Column(Integer, nullable=True)
    score = Column(Float, nullable=True)
    suggested = Column(Boolean, default=False)
    ai_suggested = Column(Boolean, default=False)
    competitor_usage = Column(JSON, nullable=True)
    source = Column(String, nullable=False, default="internal")
    
    created_by_id = Column(Integer, nullable=True)
    updated_by_id = Column(Integer, nullable=True)
    
    # Relationship to Brief for which this keyword is the focus
    briefs_as_focus = relationship("app.models.seo.Brief", back_populates="focus_keyword")
