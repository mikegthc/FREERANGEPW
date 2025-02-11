from datetime import UTC, datetime
from enum import Enum
from typing import List

from sqlalchemy import DateTime, ForeignKey, String, Text, JSON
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
    """SEO recommendations and analysis for a tracked page"""
    __tablename__ = "brief"

    id: Mapped[int] = mapped_column("id", autoincrement=True, nullable=False, unique=True, primary_key=True)
    tracked_page_id: Mapped[int] = mapped_column(ForeignKey("tracked_page.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    recommendations: Mapped[str] = mapped_column(Text)
    
    # Additional SEO-specific fields stored as JSON
    seo_analysis: Mapped[dict | None] = mapped_column(
        JSON, 
        nullable=True,
        comment="Stores structured SEO analysis data like metadata checks, content suggestions, etc."
    )

    # Audit fields
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.now(UTC))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    is_deleted: Mapped[bool] = mapped_column(default=False, index=True)

    # User references
    created_by_id: Mapped[int] = mapped_column(ForeignKey("user.id"), index=True)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("user.id"), nullable=True)

    # Relationships
    tracked_page: Mapped["TrackedPage"] = relationship(back_populates="briefs") 