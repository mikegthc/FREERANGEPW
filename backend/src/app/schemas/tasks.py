from datetime import datetime
from typing import Any

from arq.jobs import JobStatus
from pydantic import BaseModel, Field


class TaskInfo(BaseModel):
    id: str = Field(..., description="The unique identifier of the task")
    function: str = Field(..., description="The name of the function to be executed")
    status: JobStatus = Field(..., description="The current status of the task")
    result: dict[str, Any] | None = Field(
        default=None, description="The result of the task, if completed"
    )
    enqueue_time: datetime = Field(..., description="The time the task was enqueued")
    start_time: datetime | None = Field(
        default=None, description="The time the task started execution"
    )
    finish_time: datetime | None = Field(
        default=None, description="The time the task finished execution"
    )
    success: bool | None = Field(
        default=None, description="Indicates if the task completed successfully"
    )
    job_try: int | None = Field(..., description="The number of attempts made to execute the task")
