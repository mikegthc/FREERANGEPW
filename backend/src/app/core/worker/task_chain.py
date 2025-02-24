from typing import Dict, List, Optional
from datetime import datetime, UTC
from pydantic import BaseModel


class TaskError(BaseModel):
    """Model for task errors"""
    task: str
    error: str
    timestamp: str


class TaskChainState(BaseModel):
    """Model for task chain state"""
    tasks: Dict[str, bool]
    errors: List[TaskError]
    progress: int = 0
    current_task: Optional[str] = None
    started_at: str
    updated_at: str


class BriefTaskChain:
    """Tracks the state of a brief's processing tasks."""
    
    def __init__(self, brief_id: int):
        self.brief_id = brief_id
        self.state = TaskChainState(
            tasks={
                'tracked_pages': False,
                'serp_search': False,
                'competitor_scraping': False,
                'content_analysis': False,
                'keyword_extraction': False
            },
            errors=[],
            started_at=datetime.now(UTC).isoformat(),
            updated_at=datetime.now(UTC).isoformat()
        )

    @property
    def is_complete(self) -> bool:
        """Check if all tasks are complete and there are no errors."""
        return all(self.state.tasks.values()) and not self.state.errors

    @property
    def progress(self) -> int:
        """Calculate progress percentage."""
        completed = sum(1 for done in self.state.tasks.values() if done)
        total = len(self.state.tasks)
        return int((completed / total) * 100) if total > 0 else 0

    def mark_task_complete(self, task_name: str) -> None:
        """Mark a task as complete and update progress."""
        if task_name in self.state.tasks:
            self.state.tasks[task_name] = True
            self.state.progress = self.progress
            self.state.updated_at = datetime.now(UTC).isoformat()

    def set_current_task(self, task_name: str) -> None:
        """Set the currently executing task."""
        self.state.current_task = task_name
        self.state.updated_at = datetime.now(UTC).isoformat()

    def add_error(self, task_name: str, error: str) -> None:
        """Add an error for a specific task."""
        self.state.errors.append(
            TaskError(
                task=task_name,
                error=error,
                timestamp=datetime.now(UTC).isoformat()
            )
        )
        self.state.updated_at = datetime.now(UTC).isoformat()

    def to_dict(self) -> dict:
        """Convert the task chain state to a dictionary."""
        return self.state.model_dump()

    @classmethod
    def from_dict(cls, brief_id: int, data: dict) -> 'BriefTaskChain':
        """Create a TaskChain instance from a dictionary."""
        chain = cls(brief_id)
        chain.state = TaskChainState(**data)
        return chain 