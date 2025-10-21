from dataclasses import asdict

from arq import ArqRedis
from arq.jobs import Job as ArqJob
from arq.jobs import JobStatus
from fastapi import APIRouter, Depends, HTTPException

from src.app.api.dependencies import get_arq_redis_pool
from src.app.schemas.tasks import TaskInfo

router = APIRouter()


@router.get("/info/{task_id}", response_model=TaskInfo)
async def get_task(
    task_id: str,
    arq_redis: ArqRedis = Depends(get_arq_redis_pool),
) -> TaskInfo | None:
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
    job = ArqJob(task_id, arq_redis)
    if (job_info := await job.info()) is None:
        raise HTTPException(status_code=404, detail="Task not found")
    job_status: JobStatus = await job.status()

    job_info_dict = asdict(job_info)
    job_try = job_info_dict.get("job_try")

    return TaskInfo(
        id=task_id,
        function=job_info.function,
        status=job_status,
        result=job_info_dict.get("result"),
        enqueue_time=job_info.enqueue_time,
        start_time=job_info_dict.get("start_time"),
        finish_time=job_info_dict.get("finish_time"),
        success=job_info_dict.get("success"),
        job_try=int(job_try) if job_try else None,
    )
