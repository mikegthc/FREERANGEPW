from typing import Any

from arq.jobs import Job as ArqJob
from arq.jobs import JobDef
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import get_db
from src.app.core.utils import queue
from src.app.schemas.job import Job

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/task", response_model=Job, status_code=201)
async def create_task(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Create a new task."""
    return {"id": "123", "status": "pending"}


@router.get("/task/{task_id}")
async def get_task(task_id: str) -> dict[str, Any] | None:
    """Get information about a specific background task.

    Parameters
    ----------
    task_id: str
        The ID of the task.

    Returns
    -------
    Optional[dict[str, Any]]
        A dictionary containing information about the task if found, or None otherwise.
    """
    job = ArqJob(task_id, queue.pool)
    job_info: JobDef | None = await job.info()
    return vars(job_info)
