from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import Column, DateTime, Enum as SQLEnum, ForeignKey, Integer, Table
from sqlalchemy.sql import func

from ..core.db.database import Base


class TenantRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"
    VIEWER = "viewer"


tenant_user = Table(
    "tenant_user",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("user.id"), primary_key=True),
    Column("tenant_id", Integer, ForeignKey("tenant.id"), primary_key=True),
    Column("role", SQLEnum(TenantRole), default=TenantRole.MEMBER),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
) 