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
        
        # Use check_key_type to verify key type
        is_hash, _ = await check_key_type(
            redis=redis,
            key=key,
            expected_type='hash',
            delete_if_wrong_type=True,
            return_default_if_wrong_type=True
        )
        
        if is_hash:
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
        # Use check_key_type to verify key type and get value
        is_hash, hash_data = await check_key_type(
            redis=redis,
            key=key,
            expected_type='hash',
            delete_if_wrong_type=False,  # Don't delete even if wrong type
            return_default_if_wrong_type=True,
            default_value=default
        )
        
        # Return hash data or default
        return hash_data if is_hash else default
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

async def check_key_type(
    redis: Redis,
    key: str,
    expected_type: str,
    delete_if_wrong_type: bool = False,
    return_default_if_wrong_type: bool = True,
    default_value: Any = None
) -> tuple[bool, Any]:
    """
    Check if a Redis key exists and is of the expected type.
    
    Args:
        redis: Redis instance
        key: Redis key to check
        expected_type: Expected Redis type ('hash', 'string', 'list', 'set', 'zset')
        delete_if_wrong_type: Whether to delete the key if it's the wrong type
        return_default_if_wrong_type: Whether to return default_value if wrong type
        default_value: Default value to return if key doesn't exist or is wrong type
        
    Returns:
        Tuple of (is_correct_type: bool, value_or_default: Any)
    """
    try:
        # Check if key exists
        exists = await redis.exists(key)
        if not exists:
            return False, default_value
        
        # Check key type
        key_type = await redis.type(key)
        key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
        
        if key_type_str.lower() != expected_type.lower():
            logger.warning(f"Key {key} has wrong type: expected {expected_type}, got {key_type_str}")
            
            # Delete if requested
            if delete_if_wrong_type:
                logger.info(f"Deleting key {key} with wrong type {key_type_str}")
                await redis.delete(key)
                await asyncio.sleep(0.2)  # Small delay to ensure deletion propagates
            
            # Return default or raise error
            if return_default_if_wrong_type:
                return False, default_value
            else:
                raise TypeError(f"Key {key} has wrong type: expected {expected_type}, got {key_type_str}")
        
        # Get value based on type
        if expected_type.lower() == 'hash':
            result = await redis.hgetall(key)
            # Convert bytes to strings
            value = {
                k.decode('utf-8') if isinstance(k, bytes) else k: 
                v.decode('utf-8') if isinstance(v, bytes) else v 
                for k, v in result.items()
            }
        elif expected_type.lower() == 'string':
            value = await redis.get(key)
            value = value.decode('utf-8') if isinstance(value, bytes) else value
        elif expected_type.lower() == 'list':
            value = await redis.lrange(key, 0, -1)
            value = [v.decode('utf-8') if isinstance(v, bytes) else v for v in value]
        elif expected_type.lower() == 'set':
            value = await redis.smembers(key)
            value = {v.decode('utf-8') if isinstance(v, bytes) else v for v in value}
        elif expected_type.lower() == 'zset':
            value = await redis.zrange(key, 0, -1, withscores=True)
            value = [(v[0].decode('utf-8') if isinstance(v[0], bytes) else v[0], v[1]) for v in value]
        else:
            value = None
            
        return True, value
        
    except Exception as e:
        logger.error(f"Error checking key type for {key}: {str(e)}")
        return False, default_value

async def is_valid_key_type(redis: Redis, key: str, expected_type: str) -> bool:
    """
    Simple utility to check if a Redis key exists and is of the expected type.
    Unlike check_key_type, this function doesn't modify the key or return its value.
    
    Args:
        redis: Redis instance
        key: Redis key to check
        expected_type: Expected Redis type ('hash', 'string', 'list', 'set', 'zset')
        
    Returns:
        bool: True if key exists and is of the expected type, False otherwise
    """
    try:
        # Check if key exists
        exists = await redis.exists(key)
        if not exists:
            return False
        
        # Check key type
        key_type = await redis.type(key)
        key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
        
        # Return whether the type matches
        return key_type_str.lower() == expected_type.lower()
    except Exception as e:
        logger.error(f"Error checking key type for {key}: {str(e)}")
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
        # First, check if the key exists and is of the correct type
        is_hash, _ = await check_key_type(
            redis=redis,
            key=task_key,
            expected_type='hash',
            delete_if_wrong_type=True,
            return_default_if_wrong_type=True
        )
        
        # If key doesn't exist or was wrong type and deleted, ensure it's a hash
        if not is_hash:
            await ensure_hash_key(redis, task_key)
            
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

# New function to handle ARQ job status regardless of key type
async def get_arq_job_status(
    redis: Redis,
    job_id: str,
    default_value: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Get ARQ job status handling both string and hash data structures.
    
    ARQ may store job information in different Redis data structures (string or hash)
    depending on the version and configuration. This function handles either type.
    
    Args:
        redis: Redis instance
        job_id: Job ID (without 'arq:job:' prefix)
        default_value: Default value if job not found
        
    Returns:
        Dict with job status information or default_value
    """
    if default_value is None:
        default_value = {"status": "unknown"}
    
    job_key = f"arq:job:{job_id}"
    
    try:
        # Check if key exists
        exists = await redis.exists(job_key)
        if not exists:
            return default_value
        
        # Check key type
        key_type = await redis.type(job_key)
        key_type_str = key_type.decode('utf-8') if isinstance(key_type, bytes) else str(key_type)
        
        if key_type_str.lower() == 'hash':
            # If it's a hash, get all fields
            result = await redis.hgetall(job_key)
            status_data = {
                k.decode('utf-8') if isinstance(k, bytes) else k: 
                v.decode('utf-8') if isinstance(v, bytes) else v 
                for k, v in result.items()
            }
            return status_data
            
        elif key_type_str.lower() == 'string':
            # If it's a string, get the value and parse it
            value = await redis.get(job_key)
            if value:
                try:
                    # Check if it starts with pickle header (\x80\x04) which indicates serialized data
                    if value.startswith(b'\x80\x04') or value.startswith(b'\x80\x03'):
                        # This is likely pickled data - don't try to decode it as UTF-8
                        # Just return a status that indicates it's binary serialized
                        return {
                            "status": "serialized",
                            "data_type": "binary", 
                            "length": len(value),
                            "format": "pickle",
                            "raw": str(value)[:50] + "..." if len(str(value)) > 50 else str(value)
                        }
                    
                    # Try to decode as UTF-8 text
                    try:
                        value_str = value.decode('utf-8') if isinstance(value, bytes) else value
                        # Try to parse as JSON
                        if value_str.startswith('{') and value_str.endswith('}'):
                            try:
                                return json.loads(value_str)
                            except json.JSONDecodeError:
                                # Not valid JSON
                                pass
                        
                        # Return as a status field
                        return {"status": value_str}
                    except UnicodeDecodeError:
                        # Cannot decode as UTF-8, return information about binary data
                        return {
                            "status": "binary",
                            "data_type": "binary", 
                            "length": len(value),
                            "raw": str(value)[:50] + "..." if len(str(value)) > 50 else str(value)
                        }
                except Exception as e:
                    # If any parsing fails, return info about the raw value
                    return {
                        "status": "unknown",
                        "error": str(e),
                        "raw": str(value)[:50] + "..." if len(str(value)) > 50 else str(value)
                    }
        
        # Unknown type, log warning and return default
        logger.warning(f"Unknown ARQ job key type: {key_type_str} for job {job_id}")
        return default_value
        
    except Exception as e:
        logger.error(f"Error getting ARQ job status for {job_id}: {str(e)}")
        return default_value 