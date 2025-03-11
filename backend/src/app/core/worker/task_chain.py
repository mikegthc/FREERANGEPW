from typing import Dict, List, Optional
from datetime import datetime, UTC
from pydantic import BaseModel
import asyncio
import json
from loguru import logger


class TaskError(BaseModel):
    """Model for task errors"""
    task: str
    error: str
    timestamp: str
    
    model_config = {
        "extra": "ignore"
    }


class TaskChainState(BaseModel):
    """Model for task chain state"""
    tasks: Dict[str, bool]
    errors: List[TaskError]
    progress: int = 0
    current_task: Optional[str] = None
    started_at: str
    updated_at: str
    steps: Dict[str, dict] = {}  # Added steps tracking
    
    model_config = {
        "extra": "ignore"
    }


class BriefTaskChain:
    """Manages the task chain for brief processing with improved connection handling."""
    
    def __init__(self, brief_id: int):
        """Initialize with a brief ID."""
        self.brief_id = brief_id
        self._semaphore = asyncio.Semaphore(10)  # Increased from 5 to 10
        # For backward compatibility
        self._state = TaskChainState(
            tasks={
                'tracked_pages': False,
                'serp_search': False,
                'competitor_scraping': False,
                'competitor_ai_insights': False,  # Add competitor AI insights task
                'content_analysis': False,
                'keyword_extraction': False,
                'keyword_placement': False,
                'page_performance': False,
                'tracked_page_ai_insights': False,
                'performance_metrics_ai_insights': False
            },
            errors=[],
            progress=0,
            current_task=None,
            started_at=datetime.now(UTC).isoformat(),
            updated_at=datetime.now(UTC).isoformat()
        )
        
    async def reset_state(self, redis) -> bool:
        """
        Reset the task chain state when starting a new job.
        
        Args:
            redis: Redis client
            
        Returns:
            bool: Success status
        """
        if not redis:
            logger.error("Redis client not provided")
            return False
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Reset state to initial values
                new_state = {
                    "tasks": {
                        'tracked_pages': False,
                        'serp_search': False,
                        'competitor_scraping': False,
                        'competitor_ai_insights': False,
                        'content_analysis': False,
                        'keyword_extraction': False,
                        'keyword_placement': False,
                        'page_performance': False,
                        'tracked_page_ai_insights': False,
                        'performance_metrics_ai_insights': False
                    },
                    "errors": [],
                    "progress": 0,
                    "current_task": None,
                    "started_at": datetime.now(UTC).isoformat(),
                    "updated_at": datetime.now(UTC).isoformat(),
                    "steps": {}
                }
                
                # Start a new transaction
                tr = redis.pipeline()
                
                # Delete existing key to ensure clean state
                tr.delete(key)
                
                # Set new state
                for field, value in new_state.items():
                    tr.hset(key, field, json.dumps(value))
                
                # Set expiration
                tr.expire(key, 86400)  # 24 hours
                
                # Execute transaction
                await tr.execute()
                return True
                
        except Exception as e:
            logger.error(f"Failed to reset task chain state: {e}")
            return False
            
    async def update_step_progress(self, redis, task_name: str, step: str, progress: int, 
                                 total: int = 100, status: str = "in_progress", details: dict = None) -> bool:
        """
        Update progress for a specific step within a task.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            step: Name of the step
            progress: Current progress value
            total: Total progress value (default: 100)
            status: Step status (in_progress, completed, failed)
            details: Additional details about the step
            
        Returns:
            bool: Success status
        """
        if not redis:
            logger.error("Redis client not provided")
            return False
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Get existing steps data
                steps_data = await redis.hget(key, "steps")
                steps = {}
                
                if steps_data:
                    try:
                        # Decode if it's bytes
                        steps_data_str = steps_data.decode('utf-8') if isinstance(steps_data, bytes) else steps_data
                        steps = json.loads(steps_data_str)
                    except Exception as e:
                        logger.error(f"Failed to parse steps data: {e}")
                
                # Calculate percentage
                percentage = int((progress / total) * 100) if total > 0 else 0
                
                # Update step information
                step_key = f"{task_name}_{step}"
                steps[step_key] = {
                    "task": task_name,
                    "step": step,
                    "progress": progress,
                    "total": total,
                    "percentage": percentage,
                    "status": status,
                    "details": details or {},
                    "updated_at": datetime.now(UTC).isoformat()
                }
                
                # Start a new transaction for updating
                tr = redis.pipeline()
                
                # Update steps data
                tr.hset(key, "steps", json.dumps(steps))
                
                # Set expiration to prevent Redis memory issues
                tr.expire(key, 86400)  # 24 hours
                
                # Execute transaction
                await tr.execute()
                
                # Update task status if step is completed
                if status == "completed":
                    await self.update_task_status(redis, task_name, True)
                elif status == "failed":
                    await self.update_task_status(redis, task_name, False, 
                                                error=details.get("error") if details else None)
                
                return True
                
        except Exception as e:
            logger.error(f"Failed to update step progress: {e}")
            return False

    async def update_task_status(self, redis, task_name: str, status: bool, error: str = None) -> bool:
        """
        Update the status of a task in the task chain with connection safety.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            status: True if completed successfully, False otherwise
            error: Error message if status is False
            
        Returns:
            bool: Success status
        """
        if not redis:
            logger.error("Redis client not provided")
            return False
            
        try:
            # Ensure task_name and error are strings
            task_name_str = task_name.decode('utf-8') if isinstance(task_name, bytes) else task_name
            error_str = error.decode('utf-8') if error and isinstance(error, bytes) else error
            
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Use a transaction to ensure atomicity
                tr = redis.pipeline()
                
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Get existing task chain data
                tasks_future = tr.hget(key, "tasks")
                errors_future = tr.hget(key, "errors")
                
                # Execute transaction
                results = await tr.execute()
                
                # Parse results
                tasks_data = results[0]
                errors_data = results[1]
                
                # Initialize or parse tasks
                tasks = {}
                if tasks_data:
                    try:
                        # Decode if it's bytes
                        tasks_data_str = tasks_data.decode('utf-8') if isinstance(tasks_data, bytes) else tasks_data
                        tasks = json.loads(tasks_data_str)
                    except Exception as e:
                        logger.error(f"Failed to parse tasks data: {e}")
                
                # Update task status
                tasks[task_name_str] = status
                
                # Initialize or parse errors
                errors = []
                if errors_data:
                    try:
                        # Decode if it's bytes
                        errors_data_str = errors_data.decode('utf-8') if isinstance(errors_data, bytes) else errors_data
                        errors = json.loads(errors_data_str)
                    except Exception as e:
                        logger.error(f"Failed to parse errors data: {e}")
                
                # Add error if provided
                if error_str and not status:
                    errors.append({
                        "task": task_name_str,
                        "error": error_str,
                        "timestamp": datetime.now(UTC).isoformat()
                    })
                
                # Start a new transaction for updating
                tr = redis.pipeline()
                
                # Update task chain data
                tasks_set_future = tr.hset(key, "tasks", json.dumps(tasks))
                errors_set_future = tr.hset(key, "errors", json.dumps(errors))
                
                # Set expiration to prevent Redis memory issues
                expire_future = tr.expire(key, 86400)  # 24 hours
                
                # Execute transaction
                await tr.execute()
                return True
        except Exception as e:
            logger.error(f"Failed to update task status: {e}")
            return False

    async def is_complete(self, redis) -> bool:
        """
        Check if all tasks are complete and there are no errors.
        
        Args:
            redis: Redis client
            
        Returns:
            bool: True if all tasks are complete and there are no errors
        """
        task_chain = await self.get_task_chain(redis)
        tasks = task_chain.get("tasks", {})
        errors = task_chain.get("errors", [])
        
        # Check if all tasks are complete
        all_complete = all(tasks.values()) if tasks else False
        
        # Check if there are no errors
        no_errors = len(errors) == 0
        
        return all_complete and no_errors
    
    @property
    def state(self) -> TaskChainState:
        """
        Get the state of the task chain (for backward compatibility).
        
        Returns:
            TaskChainState: Task chain state
        """
        logger.warning("Using deprecated state property. Please update to use Redis-based methods.")
        return self._state

    @property
    def current_task(self) -> str:
        """Get the current task being processed."""
        # This is a property method that doesn't use Redis directly
        # It should be implemented based on your application's logic
        return "Unknown"
    
    @property
    def progress(self) -> float:
        """Calculate overall progress percentage."""
        # This is a property method that doesn't use Redis directly
        # It should be implemented based on your application's logic
        return 0.0
    
    async def get_task_chain(self, redis) -> dict:
        """
        Get the current task chain state from Redis with connection safety.
        
        Args:
            redis: Redis client
            
        Returns:
            dict: Task chain state
        """
        if not redis:
            logger.error("Redis client not provided")
            return {}
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Get task chain data
                data = await redis.hgetall(key)
                
                if not data:
                    return {
                        "tasks": {},
                        "errors": [],
                        "steps": {},
                        "started_at": datetime.now(UTC).isoformat(),
                        "updated_at": datetime.now(UTC).isoformat()
                    }
                
                # Decode byte keys
                decoded_data = {}
                for field, value in data.items():
                    # Decode field if it's bytes
                    field_str = field.decode('utf-8') if isinstance(field, bytes) else field
                    
                    try:
                        # Decode value if it's bytes
                        value_str = value.decode('utf-8') if isinstance(value, bytes) else value
                        
                        # Parse JSON for specific fields
                        if field_str in ["tasks", "errors", "steps"]:
                            try:
                                decoded_data[field_str] = json.loads(value_str)
                            except json.JSONDecodeError:
                                logger.error(f"Failed to parse JSON for {field_str}")
                                decoded_data[field_str] = {} if field_str in ["tasks", "steps"] else []
                        else:
                            decoded_data[field_str] = value_str
                    except Exception as e:
                        logger.error(f"Error decoding field {field_str}: {str(e)}")
                        decoded_data[field_str] = {} if field_str in ["tasks", "steps"] else []
                
                # Ensure required fields exist
                decoded_data.setdefault("tasks", {})
                decoded_data.setdefault("errors", [])
                decoded_data.setdefault("steps", {})
                decoded_data.setdefault("started_at", datetime.now(UTC).isoformat())
                decoded_data.setdefault("updated_at", datetime.now(UTC).isoformat())
                
                return decoded_data
        except Exception as e:
            logger.error(f"Failed to get task chain: {e}")
            return {
                "tasks": {},
                "errors": [],
                "steps": {},
                "started_at": datetime.now(UTC).isoformat(),
                "updated_at": datetime.now(UTC).isoformat()
            }

    async def mark_task_complete(self, redis, task_name: str) -> bool:
        """
        Mark a task as complete in the task chain.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            
        Returns:
            bool: Success status
        """
        # Ensure task_name is a string
        task_name_str = task_name.decode('utf-8') if isinstance(task_name, bytes) else task_name
        return await self.update_task_status(redis, task_name_str, True)
    
    async def add_error(self, redis, task_name: str, error_message: str) -> bool:
        """
        Add an error to the task chain.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            error_message: Error message
            
        Returns:
            bool: Success status
        """
        # Ensure task_name and error_message are strings
        task_name_str = task_name.decode('utf-8') if isinstance(task_name, bytes) else task_name
        error_message_str = error_message.decode('utf-8') if isinstance(error_message, bytes) else error_message
        return await self.update_task_status(redis, task_name_str, False, error_message_str)

    async def set_current_task(self, redis, task_name: str) -> bool:
        """
        Set the current task being processed.
        
        Args:
            redis: Redis client
            task_name: Name of the task
            
        Returns:
            bool: Success status
        """
        if not redis:
            logger.error("Redis client not provided")
            return False
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Set current task
                await redis.hset(key, "current_task", task_name)
                
                # Update the timestamp
                await redis.hset(key, "updated_at", datetime.now(UTC).isoformat())
                
                # Set expiration to prevent Redis memory issues
                await redis.expire(key, 86400)  # 24 hours
                
                return True
        except Exception as e:
            logger.error(f"Failed to set current task: {e}")
            return False
            
    async def update_task_details(self, redis, task_name: str, step_description: str = None, sub_step: str = None, sub_progress: int = None) -> bool:
        """
        Update detailed information about the current task processing.
        
        Args:
            redis: Redis client
            task_name: Main task name (e.g., 'serp_search')
            step_description: Human-readable description of the current step
            sub_step: Optional more granular step within the main task (e.g., 'parsing_results')
            sub_progress: Optional progress within this specific sub-step (0-100)
            
        Returns:
            bool: Success status
        """
        if not redis:
            logger.error("Redis client not provided")
            return False
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with self._semaphore:
                # Key for storing task chain data
                key = f"brief:{self.brief_id}:task_chain"
                
                # Set current task
                await redis.hset(key, "current_task", task_name)
                
                # Store the task details
                details = {
                    "main_task": task_name,
                    "description": step_description or "",
                    "sub_step": sub_step or "",
                    "sub_progress": sub_progress if sub_progress is not None else 0,
                    "updated_at": datetime.now(UTC).isoformat()
                }
                
                # Store as JSON
                await redis.hset(key, "task_details", json.dumps(details))
                
                # Update the timestamp
                await redis.hset(key, "updated_at", datetime.now(UTC).isoformat())
                
                # Set expiration to prevent Redis memory issues
                await redis.expire(key, 86400)  # 24 hours
                
                return True
        except Exception as e:
            logger.error(f"Failed to update task details: {e}")
            return False

    def _decode_redis_data(self, data):
        """
        Recursively decode Redis byte keys and values to strings.
        
        Args:
            data: Data from Redis that may contain byte keys or values
            
        Returns:
            Data with all byte keys and values decoded to strings
        """
        if isinstance(data, dict):
            return {
                (k.decode('utf-8') if isinstance(k, bytes) else k): 
                (self._decode_redis_data(v) if isinstance(v, (dict, list)) else 
                 (v.decode('utf-8') if isinstance(v, bytes) else v))
                for k, v in data.items()
            }
        elif isinstance(data, list):
            return [
                self._decode_redis_data(item) if isinstance(item, (dict, list)) else
                (item.decode('utf-8') if isinstance(item, bytes) else item)
                for item in data
            ]
        else:
            return data

    async def to_dict(self, redis) -> dict:
        """
        Convert the task chain state to a dictionary.
        
        Args:
            redis: Redis client
            
        Returns:
            dict: Task chain state as a dictionary
        """
        # Get the task chain from Redis
        task_chain = await self.get_task_chain(redis)
        
        # Decode any byte keys or values
        task_chain = self._decode_redis_data(task_chain)
        
        # Calculate progress
        tasks = task_chain.get("tasks", {})
        completed = sum(1 for done in tasks.values() if done)
        total = len(tasks) if tasks else 0
        progress = int((completed / total) * 100) if total > 0 else 0
        
        # Add progress to the task chain
        task_chain["progress"] = progress
        
        return task_chain

    @classmethod
    async def from_dict(cls, brief_id: int, redis, data: dict) -> 'BriefTaskChain':
        """
        Create a task chain from a dictionary with Redis storage.
        
        Args:
            brief_id: Brief ID
            redis: Redis client
            data: Task chain data
            
        Returns:
            BriefTaskChain: Task chain instance
        """
        task_chain = cls(brief_id)
        
        if not redis:
            logger.error("Redis client not provided")
            return task_chain
            
        try:
            # Use semaphore to limit concurrent Redis operations
            async with task_chain._semaphore:
                # Key for storing task chain data
                key = f"brief:{brief_id}:task_chain"
                
                # Start a transaction
                tr = redis.pipeline()
                
                # Store task chain data
                from datetime import datetime
                
                # Set default values if not provided
                data.setdefault("tasks", {})
                data.setdefault("errors", [])
                data.setdefault("started_at", datetime.now(UTC).isoformat())
                data.setdefault("updated_at", datetime.now(UTC).isoformat())
                
                # Store each field
                for field, value in data.items():
                    if field in ["tasks", "errors"]:
                        tr.hset(key, field, json.dumps(value))
                    else:
                        tr.hset(key, field, value)
                
                # Set expiration to prevent Redis memory issues
                tr.expire(key, 86400)  # 24 hours
                
                # Execute transaction
                await tr.execute()
        except Exception as e:
            logger.error(f"Failed to store task chain: {e}")
        
        return task_chain 

    def get_all_task_ids(self) -> List[str]:
        """
        Get all possible task IDs associated with this brief.
        This is used for cleanup purposes to ensure all related jobs can be reprocessed.
        
        Returns:
            List[str]: List of task IDs that could be associated with this brief
        """
        # Get the brief ID as a string
        brief_id_str = str(self.brief_id)
        
        # Generate the main brief processing job ID
        task_ids = [f"process_brief_{brief_id_str}"]
        
        # Add standard task types associated with briefs
        standard_tasks = [
            'tracked_pages',
            'serp_search',
            'competitor_scraping',
            'competitor_ai_insights',  # Add competitor AI insights task
            'content_analysis', 
            'keyword_extraction',
            'tracked_page_ai_insights',
            'performance_metrics_ai_insights'
        ]
        
        # Add each standard task
        for task_type in standard_tasks:
            task_ids.append(f"{task_type}_{brief_id_str}")
        
        # Add deterministic job IDs for related operations
        deterministic_tasks = [
            ('tracked_page', brief_id_str),
            ('serp_search', brief_id_str),
            ('competitor_scrape', brief_id_str),
            ('analyze_content', brief_id_str),
            ('extract_headings', brief_id_str),
            ('extract_keywords', brief_id_str),
            ('analyze_snapshot', brief_id_str),
            ('tracked_page_ai_insights', brief_id_str)  # Add our new task
        ]
        
        # Add each deterministic task
        for task_type, entity_id in deterministic_tasks:
            task_ids.append(f"{task_type}_{entity_id}")
        
        return task_ids 

async def calculate_progress(task_chain: 'BriefTaskChain', redis) -> int:
    """
    Calculate the progress percentage from the task chain data in Redis.
    
    Args:
        task_chain: The task chain object
        redis: Redis client
        
    Returns:
        int: Progress percentage (0-100)
    """
    try:
        # Get the task chain data from Redis
        task_chain_data = await task_chain.get_task_chain(redis)
        
        # Get the tasks dictionary
        tasks = task_chain_data.get("tasks", {})
        
        # Calculate progress
        if not tasks:
            return 0
            
        completed = sum(1 for done in tasks.values() if done)
        total = len(tasks)
        
        # Calculate percentage
        progress = int((completed / total) * 100) if total > 0 else 0
        
        return progress
    except Exception as e:
        logger.error(f"Error calculating progress: {str(e)}")
        return 0 