from enum import Enum
from datetime import datetime, UTC
from sqlalchemy import Table, Column, Integer, String, ForeignKey, DateTime, Enum as SQLEnum

from app.core.db.database import Base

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
    Column("role", SQLEnum(TenantRole), nullable=False),
    Column("created_at", DateTime(timezone=True), default=datetime.now(UTC)),
) 