"""CRUD operations for SEO models."""

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, not_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.config import settings
from src.app.core.db.crud_base import BaseCRUD
from src.app.models.enums import PageStatus, PageType
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant, TenantBalance, TenantSpendingEvent
from src.app.schemas.seo import (
    BriefCreateDB,
    BriefUpdate,
    TenantBalanceCreateDB,
    TenantBalanceUpdate,
    TenantCreateDB,
    TenantSpendingEventCreateDB,
    TenantSpendingEventUpdate,
    TenantUpdate,
)


class TenantCRUD(BaseCRUD[Tenant, TenantCreateDB, TenantUpdate]):
    """CRUD for tenant model."""

    async def get_by_name(self, db: AsyncSession, *, name: str) -> Tenant | None:
        """Get tenant by name."""
        query = select(self.model).where(self.model.name == name, self.model.is_deleted.is_(False))
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_domain(self, db: AsyncSession, *, domain: str) -> Tenant | None:
        """Get tenant by domain."""
        query = select(self.model).where(self.model.domain == domain, self.model.is_deleted.is_(False))
        result = await db.execute(query)
        return result.scalar_one_or_none()


class TenantBalanceCRUD(
    BaseCRUD[TenantBalance, TenantBalanceCreateDB, TenantBalanceUpdate]
):
    """CRUD for tenant balance model."""

    async def get_by_tenant(
        self, db: AsyncSession, *, tenant_id: int
    ) -> TenantBalance | None:
        """Get balance row for a given tenant."""
        stmt = select(self.model).where(self.model.tenant_id == tenant_id)
        # balance rows are not soft-deleted in your model, so no is_deleted check here
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_for_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        total_quota: Decimal,
        monthly_quota: Decimal,
    ) -> TenantBalance:
        """Create or update the balance for a tenant."""
        balance = await self.get_by_tenant(db, tenant_id=tenant_id)
        obj_in: TenantBalanceCreateDB | TenantBalanceUpdate
        if balance is None:
            obj_in = TenantBalanceCreateDB(
                tenant_id=tenant_id,
                total_quota=total_quota,
                monthly_quota=monthly_quota,
            )
            return await self.create(db, obj_in=obj_in)

        obj_in = TenantBalanceUpdate(
            total_quota=total_quota,
            monthly_quota=monthly_quota,
        )
        return await self.update(db, db_obj=balance, obj_in=obj_in)


class TenantSpendingEventCRUD(
    BaseCRUD[
        TenantSpendingEvent, TenantSpendingEventCreateDB, TenantSpendingEventUpdate
    ]
):
    """CRUD for tenant spending events with aggregation helpers."""

    @staticmethod
    def _month_range(year: int, month: int) -> tuple[datetime, datetime]:
        """Inclusive start, exclusive end (UTC) for a month."""
        start = datetime(year, month, 1, tzinfo=UTC)
        if month == 12:
            end = datetime(year + 1, 1, 1, tzinfo=UTC)
        else:
            end = datetime(year, month + 1, 1, tzinfo=UTC)
        return start, end

    async def _aggregate_amount(
        self,
        db: AsyncSession,
        *,
        tenant_id: int | None = None,
        user_id: int | None = None,
        document_id: int | None = None,
        year: int | None = None,
        month: int | None = None,
        include_deleted: bool = False,
    ) -> Decimal:
        """Internal helper: sum amount with various filters."""
        stmt = select(func.coalesce(func.sum(self.model.amount), 0))

        if tenant_id is not None:
            stmt = stmt.where(self.model.tenant_id == tenant_id)
        if user_id is not None:
            stmt = stmt.where(self.model.user_id == user_id)
        if document_id is not None:
            stmt = stmt.where(self.model.document_id == document_id)

        if year is not None and month is not None:
            start, end = self._month_range(year, month)
            stmt = stmt.where(
                self.model.created_at >= start, self.model.created_at < end
            )

        if not include_deleted and hasattr(self.model, "is_deleted"):
            stmt = stmt.where(not_(self.model.is_deleted))

        result = await db.execute(stmt)
        return result.scalar_one()

    # ---------- Per-tenant aggregations ----------

    async def get_total_spent_for_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        include_deleted: bool = False,
    ) -> Decimal:
        """All-time total amount spent by a tenant."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            include_deleted=include_deleted,
        )

    async def get_monthly_spent_for_tenant(
        self,
        db: AsyncSession,
        *,
        tenant_id: int,
        year: int,
        month: int,
        include_deleted: bool = False,
    ) -> Decimal:
        """Total amount spent by a tenant in a specific month."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            year=year,
            month=month,
            include_deleted=include_deleted,
        )

    # ---------- Per-user aggregations ----------

    async def get_total_spent_for_user(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        tenant_id: int | None = None,
        include_deleted: bool = False,
    ) -> Decimal:
        """All-time total amount spent by a user (optionally within a tenant)."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            include_deleted=include_deleted,
        )

    async def get_monthly_spent_for_user(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        year: int,
        month: int,
        tenant_id: int | None = None,
        include_deleted: bool = False,
    ) -> Decimal:
        """Total amount spent by a user in a given month (optionally within a tenant)."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            year=year,
            month=month,
            include_deleted=include_deleted,
        )

    # ---------- Per-document aggregations ----------

    async def get_total_spent_for_document(
        self,
        db: AsyncSession,
        *,
        document_id: int,
        tenant_id: int | None = None,
        include_deleted: bool = False,
    ) -> Decimal:
        """All-time total amount spent on a document (optionally within a tenant)."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            document_id=document_id,
            include_deleted=include_deleted,
        )

    async def get_monthly_spent_for_document(
        self,
        db: AsyncSession,
        *,
        document_id: int,
        year: int,
        month: int,
        tenant_id: int | None = None,
        include_deleted: bool = False,
    ) -> Decimal:
        """Total amount spent on a document in a given month (optionally within a tenant)."""
        return await self._aggregate_amount(
            db,
            tenant_id=tenant_id,
            document_id=document_id,
            year=year,
            month=month,
            include_deleted=include_deleted,
        )


class BriefCRUD(BaseCRUD[Brief, BriefCreateDB, BriefUpdate]):
    """CRUD for brief model."""

    async def create(self, db: AsyncSession, *, obj_in: BriefCreateDB) -> Brief:
        """Create a new brief."""
        # Get tenant to verify it exists
        tenant_query = select(Tenant).where(Tenant.id == obj_in.tenant_id)
        tenant = (await db.execute(tenant_query)).scalar_one_or_none()
        if not tenant:
            raise HTTPException(status_code=404, detail="Tenant not found")

        # Extract URL and exclude it from obj_data
        url = obj_in.url
        obj_data = obj_in.model_dump(exclude={"url"})

        # set defult scoring weights
        if "brief_metadata" not in obj_data:
            obj_data["analysis_metadata"] = {}
        obj_data["analysis_metadata"][
            "keyword_scoring_weights"
        ] = settings.KEYWORD_SCORING_WEIGHTS

        # Create brief without URL
        db_obj = self.model(**obj_data)

        # Set created_at with timezone
        now = datetime.now(UTC)
        db_obj.created_at = now
        db_obj.updated_at = now

        # Add to session and flush to get ID
        db.add(db_obj)
        await db.flush()

        # Set URL if provided
        if url:
            # Create tracked page directly
            from ..models.tracked_page import TrackedPage

            page = TrackedPage(
                main_url=str(url),
                document_id=db_obj.id,
                language=db_obj.language,
                page_type=PageType.LANDING,
                status=PageStatus.ACTIVE,
                tenant_id=tenant.id,
            )
            db.add(page)

        await db.commit()

        # Refresh with eager loading
        stmt = select(self.model).options(selectinload(self.model.tracked_pages)).where(self.model.id == db_obj.id)
        result = await db.execute(stmt)
        return result.scalar_one()

    async def get_by_tenant(
        self, db: AsyncSession, *, tenant_id: int, skip: int = 0, limit: int = 100
    ) -> Sequence[Brief]:
        """Get briefs by tenant."""
        query = (
            select(self.model)
            .where(self.model.tenant_id == tenant_id, self.model.is_deleted.is_(False))
            .offset(skip)
            .limit(limit)
        )
        result = await db.execute(query)
        return result.scalars().all()


crud_tenants = TenantCRUD(Tenant)
crud_tenant_balances = TenantBalanceCRUD(TenantBalance)
crud_tenant_spending_events = TenantSpendingEventCRUD(TenantSpendingEvent)
crud_briefs = BriefCRUD(Brief)
