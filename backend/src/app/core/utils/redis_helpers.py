"""
Redis helpers for robust task status management.

This module provides utility functions to handle common Redis operations
with proper error handling, type checking, and recovery mechanisms.
"""

import asyncio
import json
from datetime import datetime, UTC
from typing import Any, Dict, Optional, Union
from loguru import logger
from redis.asyncio import Redis

async def safe_hset(
    redis: Redis, 
    key: str, 
    field: str, 
    value: Any, 
    expire_seconds: int = 3600
) -> bool:
    """
    Safely set a hash field with proper error handling and type checking.
    
    Args:
        redis: Redis instance
        key: Redis key
        field: Hash field
        value: Value to set
        expire_seconds: Expiration time in seconds (default: 1 hour)
        
    Returns:
        bool: True if operation succeeded, False otherwise
    """
    try:
        # Ensure key exists and is a hash
        await ensure_hash_key(redis, key, expire_seconds)
        
        # Set field
        await redis.hset(key, field, str(value))
        return True
    except Exception as e:
        logger.error(f"Error setting hash field {field} for key {key}: {str(e)}")
        return False

async def safe_hmset(
    redis: Redis, 
    key: str, 
    mapping: Dict[str, Any], 
    expire_seconds: int = 3600
) -> bool:
    """
    Safely set multiple hash fields with proper error handling and type checking.
    
    Args:
        redis: Redis instance
        key: Redis key
        mapping: Dictionary of field-value pairs
        expire_seconds: Expiration time in seconds (default: 1 hour)
        
    Returns:
        bool: True if operation succeeded, False otherwise
    """
    try:
        # Convert all values to strings
        str_mapping = {k: str(v) for k, v in mapping.items()}
        
        # Check if key exists
        exists = await redis.exists(key)
        
        if exists:
            # Check key type
            key_type = await redis.type(key)
            key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
            
            if key_type_str != 'hash':
                # Delete and recreate if wrong type
                logger.warning(f"Key {key} has wrong type {key_type_str}, recreating")
                await redis.delete(key)
                await asyncio.sleep(0.2)  # Small delay to ensure deletion propagates
                await redis.hmset(key, str_mapping)
                await redis.expire(key, expire_seconds)
            else:
                # Update existing hash
                await redis.hmset(key, str_mapping)
                # Refresh expiration
                await redis.expire(key, expire_seconds)
        else:
            # Create new hash
            await redis.hmset(key, str_mapping)
            await redis.expire(key, expire_seconds)
        
        return True
    except Exception as e:
        # Try to recover from WRONGTYPE error
        if "WRONGTYPE" in str(e):
            try:
                logger.warning(f"WRONGTYPE error on {key}, attempting recovery")
                await redis.delete(key)
                await asyncio.sleep(0.5)  # Longer delay to ensure deletion propagates
                await redis.hmset(key, str_mapping)
                await redis.expire(key, expire_seconds)
                return True
            except Exception as recovery_error:
                logger.error(f"Failed to recover from WRONGTYPE error: {str(recovery_error)}")
                return False
        else:
            logger.error(f"Error setting hash fields for key {key}: {str(e)}")
            return False

async def safe_hget(
    redis: Redis, 
    key: str, 
    field: str, 
    default: Any = None
) -> Any:
    """
    Safely get a hash field with proper error handling.
    
    Args:
        redis: Redis instance
        key: Redis key
        field: Hash field
        default: Default value if field doesn't exist or error occurs
        
    Returns:
        Any: Field value or default
    """
    try:
        # Check if key exists
        exists = await redis.exists(key)
        if not exists:
            return default
        
        # Check key type
        key_type = await redis.type(key)
        key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
        
        if key_type_str != 'hash':
            logger.warning(f"Key {key} has wrong type {key_type_str}, returning default")
            return default
        
        # Get field
        value = await redis.hget(key, field)
        
        # Return None if field doesn't exist
        if value is None:
            return default
        
        # Convert bytes to string
        return value.decode('utf-8') if isinstance(value, bytes) else value
    except Exception as e:
        logger.error(f"Error getting hash field {field} for key {key}: {str(e)}")
        return default

async def safe_hgetall(
    redis: Redis, 
    key: str, 
    default: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Safely get all hash fields with proper error handling.
    
    Args:
        redis: Redis instance
        key: Redis key
        default: Default value if key doesn't exist or error occurs
        
    Returns:
        Dict[str, Any]: Dictionary of field-value pairs or default
    """
    if default is None:
        default = {}
    
    try:
        # Check if key exists
        exists = await redis.exists(key)
        if not exists:
            return default
        
        # Check key type
        key_type = await redis.type(key)
        key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
        
        if key_type_str != 'hash':
            logger.warning(f"Key {key} has wrong type {key_type_str}, returning default")
            return default
        
        # Get all fields
        result = await redis.hgetall(key)
        
        # Convert bytes to strings
        return {
            k.decode('utf-8') if isinstance(k, bytes) else k: 
            v.decode('utf-8') if isinstance(v, bytes) else v 
            for k, v in result.items()
        }
    except Exception as e:
        logger.error(f"Error getting all hash fields for key {key}: {str(e)}")
        return default

async def ensure_hash_key(
    redis: Redis, 
    key: str, 
    expire_seconds: int = 3600
) -> bool:
    """
    Ensure a Redis key exists and is a hash.
    
    Args:
        redis: Redis instance
        key: Redis key
        expire_seconds: Expiration time in seconds (default: 1 hour)
        
    Returns:
        bool: True if key exists and is a hash after the operation, False otherwise
    """
    try:
        # Check if key exists
        exists = await redis.exists(key)
        
        if exists:
            # Check key type
            key_type = await redis.type(key)
            key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
            
            if key_type_str != 'hash':
                # Delete and recreate if wrong type
                logger.warning(f"Key {key} has wrong type {key_type_str}, recreating")
                await redis.delete(key)
                await asyncio.sleep(0.2)  # Small delay to ensure deletion propagates
                # Create empty hash
                await redis.hset(key, "created_at", str(datetime.now(UTC).timestamp()))
                await redis.expire(key, expire_seconds)
            else:
                # Refresh expiration
                await redis.expire(key, expire_seconds)
        else:
            # Create new hash
            await redis.hset(key, "created_at", str(datetime.now(UTC).timestamp()))
            await redis.expire(key, expire_seconds)
        
        return True
    except Exception as e:
        logger.error(f"Error ensuring hash key {key}: {str(e)}")
        return False

async def update_task_status(
    redis: Redis,
    task_key: str,
    status: str,
    progress: Optional[Union[int, str]] = None,
    task_name: Optional[str] = None,
    error: Optional[str] = None,
    result: Optional[Any] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> bool:
    """
    Update task status in Redis with robust error handling.
    
    Args:
        redis: Redis instance
        task_key: Redis key for the task
        status: Task status (running, completed, failed, etc.)
        progress: Progress value (0-100)
        task_name: Name of the task
        error: Error message if status is failed
        result: Task result if status is completed
        metadata: Additional metadata to store
        
    Returns:
        bool: True if operation succeeded, False otherwise
    """
    try:
        # Prepare data
        data = {"status": status}
        
        # Add timestamp based on status
        if status == "running":
            data["start_time"] = str(datetime.now(UTC).timestamp())
        elif status in ["completed", "failed", "timeout"]:
            data["end_time"] = str(datetime.now(UTC).timestamp())
        
        # Add optional fields
        data["updated_at"] = str(datetime.now(UTC).timestamp())
        
        if progress is not None:
            data["progress"] = str(progress)
        
        if task_name is not None:
            data["name"] = task_name
        
        if error is not None and status == "failed":
            data["error"] = error
        
        if result is not None and status == "completed":
            try:
                if isinstance(result, (dict, list)):
                    data["result"] = json.dumps(result)
                else:
                    data["result"] = str(result)
            except:
                data["result"] = str(result)
        
        # Add additional metadata
        if metadata:
            for k, v in metadata.items():
                # Skip None values and reserved keys
                if v is not None and k not in ["status", "progress", "error", "result"]:
                    data[k] = str(v)
        
        # Update hash
        return await safe_hmset(redis, task_key, data)
    except Exception as e:
        logger.error(f"Error updating task status for {task_key}: {str(e)}")
        return False 