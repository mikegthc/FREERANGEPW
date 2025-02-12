"""This module defines relationships between models after they are defined to avoid circular imports."""

from sqlalchemy.orm import relationship

from .tenant import Tenant
from .project import Project

def configure_relationships():
    """Configure relationships after all models are loaded."""
    Project.tenant = relationship("Tenant", back_populates="projects")
    Tenant.projects = relationship("Project", back_populates="tenant", cascade="all, delete-orphan") 