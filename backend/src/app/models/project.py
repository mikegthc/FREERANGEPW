from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship
from ..core.db.base_model import Base

class Project(Base):
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id"), nullable=False)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    is_deleted = Column(Boolean, default=False)

    # Relationships
    tenant = relationship("Tenant", back_populates="projects")
    briefs = relationship("app.models.seo.Brief", back_populates="project", cascade="all, delete-orphan")
