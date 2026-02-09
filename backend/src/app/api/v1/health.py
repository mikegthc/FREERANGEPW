from datetime import UTC, datetime
from enum import Enum
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from arq import ArqRedis
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.api.dependencies import get_arq_redis_pool
from src.app.core.config import settings
from src.app.core.db.database import get_db

router = APIRouter(tags=["health"])

class HealthStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"

def _parse_arq_health_timestamp(
    health_str: str, max_age_seconds: int = 60
) -> tuple[bool, str]:
    """Parse arq health check string and determine if worker is healthy.

    arq stores health check data in format: "MMM-DD HH:MM:SS j_complete=N j_failed=N ..."
    The timestamp is in server local time, not UTC.

    Args:
        health_str: The raw health check string from arq Redis key
        max_age_seconds: Maximum age in seconds to consider worker healthy (default: 60)

    Returns:
        Tuple of (is_healthy, status_message)
    """
    from datetime import datetime

    # Parse timestamp from beginning of string (format: "Jan-22 18:59:38 ...")
    parts = health_str.split(" ", 2)
    if len(parts) < 2:
        # Unexpected format but key exists - assume healthy
        return True, "healthy (active)"

    timestamp_str = f"{parts[0]} {parts[1]}"
    try:
        # Parse the timestamp (format: "Jan-22 18:59:38")
        # arq uses server local time, so we compare against local time
        now = datetime.now()
        current_year = now.year

        health_time = datetime.strptime(
            f"{current_year} {timestamp_str}", "%Y %b-%d %H:%M:%S"
        )

        # Calculate time difference
        diff_seconds = (now - health_time).total_seconds()

        # Handle year boundary (if health_time appears to be in the future)
        if diff_seconds < -86400:  # More than 1 day in the future
            health_time = health_time.replace(year=current_year - 1)
            diff_seconds = (now - health_time).total_seconds()

        # Check if within acceptable age
        if diff_seconds < max_age_seconds:
            return True, "healthy"
        else:
            return False, f"degraded (last ping {int(diff_seconds)}s ago)"
    except ValueError:
        # Couldn't parse timestamp - worker exists but format unexpected
        return True, "healthy (active)"


async def _check_migrations_current(
    db: AsyncSession,
) -> tuple[bool, str]:
    """Check if database migrations are up to date.

    Compares the current database revision against the head revision
    from migration scripts.

    Args:
        db: Async database session

    Returns:
        Tuple of (is_current, status_message)
    """
    try:
        result = await db.execute(text("SELECT version_num FROM alembic_version"))
        row = result.fetchone()
        current_rev = row[0] if row else None

        backend_dir = Path(__file__).parent.parent.parent.parent.parent
        alembic_cfg = AlembicConfig(str(backend_dir / "alembic.ini"))
        # Set script_location to absolute path since alembic.ini uses relative path
        alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
        script = ScriptDirectory.from_config(alembic_cfg)
        head_rev = script.get_current_head()

        if head_rev is None:
            return False, "no migration scripts found"
        elif current_rev == head_rev:
            return True, "current"
        elif current_rev is None:
            return False, "no migrations applied"
        else:
            return False, f"behind (current: {current_rev[:8]}, head: {head_rev[:8]})"
    except Exception as e:
        return False, f"error: {str(e)}"


def _check_required_config() -> tuple[bool, str]:
    """Check if required configuration is loaded.

    Validates that critical environment variables that have no defaults
    are properly set for the application to function.

    Returns:
        Tuple of (is_valid, status_message)
    """
    missing_config = []

    # Check OpenAI/Azure config based on API type (these have empty defaults)
    if settings.OPENAI_API_TYPE == "openai" and not settings.OPENAI_API_KEY:
        missing_config.append("OPENAI_API_KEY")
    if settings.OPENAI_API_TYPE == "azure":
        if not settings.AZURE_OPENAI_API_KEY:
            missing_config.append("AZURE_OPENAI_API_KEY")
        if not settings.AZURE_OPENAI_ENDPOINT:
            missing_config.append("AZURE_OPENAI_ENDPOINT")
        if not settings.AZURE_OPENAI_API_VERSION:
            missing_config.append("AZURE_OPENAI_API_VERSION")

    if missing_config:
        return False, f"missing: {', '.join(missing_config)}"
    return True, "loaded"


@router.get("/")
@router.get("/live")
async def liveness() -> dict[str, str]:
    """Basic liveness check - is process alive?"""
    return {"status": "ok"}

@router.get("/ready")
async def readiness(
    db: AsyncSession = Depends(get_db),
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> JSONResponse:
    """Readiness check - can accept traffic?"""
    checks = {}
    overall_status = HealthStatus.HEALTHY

    # Check database
    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = "healthy"
    except Exception as e:
        checks["database"] = f"unhealthy:{str(e)}"
        overall_status = HealthStatus.UNHEALTHY

    # Check Redis
    try:
        await arq_redis.ping()
        checks["redis"] = "healthy"
    except Exception as e:
        checks["redis"] = f"unhealthy:{str(e)}"
        overall_status = HealthStatus.UNHEALTHY

    # Check worker
    try:
        # arq sets this key with format: "MMM-DD HH:MM:SS j_complete=N j_failed=N ..."
        last_health_check = await arq_redis.get(
            f"{settings.WORKER_QUEUE_NAME}:health-check"
        )

        if last_health_check:
            # Decode bytes if necessary
            health_str = (
                last_health_check.decode()
                if isinstance(last_health_check, bytes)
                else str(last_health_check)
            )

            is_healthy, status_message = _parse_arq_health_timestamp(health_str)
            checks["worker"] = status_message
            if not is_healthy:
                overall_status = HealthStatus.DEGRADED
        else:
            checks["worker"] = "degraded (no health check data)"
            overall_status = HealthStatus.DEGRADED
    except Exception as e:
        checks["worker"] = f"unknown:{str(e)}"

    status_code = 200 if overall_status == HealthStatus.HEALTHY else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": overall_status.value,
            "checks": checks,
            "timestamp": datetime.now(UTC).isoformat()
        }
    )


@router.get("/startup")
async def startup(
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    """Startup check - has initialization completed?

    Checks:
    - Database migrations are current
    - Required configuration is loaded
    """
    checks = {}
    is_ready = True

    # Check migrations
    migrations_ok, migrations_status = await _check_migrations_current(db)
    checks["migrations"] = migrations_status
    if not migrations_ok:
        is_ready = False

    # Check required config
    config_ok, config_status = _check_required_config()
    checks["config"] = config_status
    if not config_ok:
        is_ready = False

    status_code = 200 if is_ready else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ok" if is_ready else "not_ready",
            "checks": checks,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )
