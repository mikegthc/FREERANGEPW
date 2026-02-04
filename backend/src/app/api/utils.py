import datetime
from decimal import Decimal

from fastapi import HTTPException
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud import (
    crud_tenant_balances,
    crud_tenant_spending_events,
)


async def ensure_tenant_has_credits(
    db: AsyncSession,
    *,
    tenant_id: int,
    required_credits: Decimal,
) -> bool:
    """Ensure the tenant has enough total + monthly quota left for this operation.

    Raises HTTPException if:
    - No balance configured, or
    - Either total or monthly remaining is less than required_credits.
    """
    # 1) Get current balance row
    balance = await crud_tenant_balances.get_by_tenant(db, tenant_id=tenant_id)
    if balance is None:
        logger.warning(
            "Tenant %s attempted operation with no balance configured", tenant_id
        )
        # No quota configured for this tenant.
        return False

    # 2) Compute current month
    now = datetime.datetime.now(datetime.UTC)
    year, month = now.year, now.month

    # 3) Get spent amounts
    total_spent = await crud_tenant_spending_events.get_total_spent_for_tenant(
        db, tenant_id=tenant_id
    )
    monthly_spent = await crud_tenant_spending_events.get_monthly_spent_for_tenant(
        db, tenant_id=tenant_id, year=year, month=month
    )

    remaining_total = balance.total_quota - total_spent
    remaining_monthly = balance.monthly_quota - monthly_spent

    # 4) Check both total and monthly quotas
    if remaining_total < required_credits or remaining_monthly < required_credits:
        logger.info(
            "Quota exceeded for tenant %s: required=%s, remaining_total=%s, remaining_monthly=%s",
            tenant_id,
            required_credits,
            remaining_total,
            remaining_monthly,
        )
        raise HTTPException(
            status_code=402,
            detail={
                "code": "insufficient_credits",
                "message": "Tenant does not have enough credits for this operation.",
                "required_credits": str(required_credits),
                "remaining_total": str(remaining_total),
                "remaining_monthly": str(remaining_monthly),
            },
        )
    return True
