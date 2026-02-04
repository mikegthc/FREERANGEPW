from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Numeric,
    String,
    Text,
)
from sqlalchemy.ext.associationproxy import association_proxy
from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from src.app.core.db.base_model import Base
from src.app.models.enums import SpendingOperation

if TYPE_CHECKING:
    from .seo import Brief, Document
    from .tenant_user import TenantUser
    from .tracked_page import TrackedPage
    from .user import User


# Remove existing 'tenants' table if already registered to avoid redefinition errors
if "tenants" in Base.metadata.tables:
    del Base.metadata.tables["tenants"]


class TenantBalance(Base):
    """Snapshot of a tenant's quotas and cached aggregates.

    - total_quota / monthly_quota: configured limits (all-time and per month)
    """

    __tablename__ = "tenant_balances"

    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id"),
        nullable=False,
        unique=True,
        index=True,
    )

    # configured limits
    total_quota: Mapped[Decimal] = mapped_column(
        Numeric(precision=18, scale=6),
        nullable=False,
    )
    monthly_quota: Mapped[Decimal] = mapped_column(
        Numeric(precision=18, scale=6),
        nullable=False,
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="balance")

    def __repr__(self) -> str:
        return (
            f"<TenantBalance tenant_id={self.tenant_id} "
            f"total_quota={self.total_quota} monthly_quota={self.monthly_quota}>"
        )


class TenantSpendingEvent(Base):
    """Append-only ledger of spending events per tenant.

    Rows MUST NOT be updated or deleted; only inserted.
    """

    __tablename__ = "tenant_spending_events"

    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id"),
        nullable=True,
        index=True,
    )

    # e.g. "completion", "embedding", "scrape", ...
    operation: Mapped[SpendingOperation] = mapped_column(String(50), nullable=False)

    # Positive charge amount (use DECIMAL/NUMERIC for money/credits)
    amount: Mapped[Decimal] = mapped_column(
        Numeric(precision=18, scale=6),
        nullable=False,
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="spending_events")

    # You can add these if your models are named like this; otherwise rename:
    user: Mapped["User"] = relationship("User", back_populates="spending_events")
    document: Mapped["Document"] = relationship(
        "Document", back_populates="spending_events"
    )

    def __repr__(self) -> str:
        return (
            f"<TenantSpendingEvent id={self.id} tenant_id={self.tenant_id} "
            f"operation={self.operation!r} amount={self.amount}>"
        )


class Tenant(Base):
    """Tenant model."""

    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain: Mapped[str | None] = mapped_column(nullable=True)

    # Relationships
    tenant_users: Mapped[list["TenantUser"]] = relationship(
        "TenantUser", back_populates="tenant", cascade="all, delete-orphan"
    )
    users = association_proxy("tenant_users", "user")

    briefs: Mapped[list["Brief"]] = relationship("Brief", back_populates="tenant", cascade="all, delete-orphan")
    tracked_pages: Mapped[list["TrackedPage"]] = relationship(
        "TrackedPage", back_populates="tenant", cascade="all, delete-orphan"
    )

    balance: Mapped[TenantBalance | None] = relationship(
        "TenantBalance",
        back_populates="tenant",
        uselist=False,
        cascade="all, delete-orphan",
    )

    spending_events: Mapped[list[TenantSpendingEvent]] = relationship(
        "TenantSpendingEvent",
        back_populates="tenant",
        cascade="all, delete-orphan",
    )

    def __str__(self) -> str:
        return f"{self.name} ({self.id})"

    def __repr__(self) -> str:
        return self.__str__()
