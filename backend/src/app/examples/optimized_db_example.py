"""
Example demonstrating the optimized database transaction pattern.

This example shows how to use the optimized transaction pattern for long-running
operations where you want to release database locks as early as possible.
"""

import asyncio
import logging
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.db_transaction import (
    get_db_session,
    optimized_transaction_pattern,
    with_transaction_retry,
    DatabaseLock
)
from src.app.models.seo import Brief
from src.app.models.user import User

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


async def process_brief_data(brief_data: dict) -> dict:
    """
    Simulate a long-running data processing operation.
    
    This function doesn't need database access while it's running,
    so we can release database locks before calling it.
    
    Args:
        brief_data: Brief data to process
        
    Returns:
        Processed brief data
    """
    # Simulate a long-running operation
    await asyncio.sleep(2)
    
    # Process the data
    result = {
        "title": brief_data["title"].upper(),
        "content": f"Processed: {brief_data['content']}",
        "keywords": brief_data.get("keywords", []) + ["additional_keyword"],
    }
    
    return result


async def traditional_approach(brief_id: int) -> Brief:
    """
    Traditional approach that holds database locks for the entire operation.
    
    This approach is problematic for long-running operations because it
    holds database locks for the entire duration, potentially causing deadlocks.
    
    Args:
        brief_id: ID of the brief to process
        
    Returns:
        Updated brief
    """
    async with get_db_session() as session:
        async with session.begin():
            # Step 1: Query data
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            # Convert to dict for processing
            brief_data = {
                "id": brief.id,
                "title": brief.title,
                "content": brief.content,
                "keywords": brief.keywords,
            }
            
            # Step 2: Process data (while holding locks)
            result = await process_brief_data(brief_data)
            
            # Step 3: Update database
            brief.status = "processing"
            brief.title = result["title"]
            brief.content = result["content"]
            brief.keywords = result["keywords"]
            
            # Commit happens at the end of the context manager
            
    return brief


async def optimized_approach(brief_id: int) -> Brief:
    """
    Optimized approach that releases database locks early.
    
    This approach queries the data, commits the transaction to release locks,
    processes the data without holding locks, and then opens a new transaction
    only when ready to write back to the database.
    
    Args:
        brief_id: ID of the brief to process
        
    Returns:
        Updated brief
    """
    async with optimized_transaction_pattern() as session:
        # Step 1: Query data with a short transaction
        async with session.begin():
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            # Convert to dict for processing
            brief_data = {
                "id": brief.id,
                "title": brief.title,
                "content": brief.content,
                "keywords": brief.keywords,
            }
            
            # Commit happens here, releasing locks
        
        # Step 2: Process data (without holding locks)
        result = await process_brief_data(brief_data)
        
        # Step 3: Update database with a new transaction
        async with session.begin():
            # Refresh the brief in case it was modified by another transaction
            brief = await session.get(Brief, brief_id)
            if not brief:
                raise ValueError(f"Brief {brief_id} not found")
            
            brief.status = "processing"
            brief.title = result["title"]
            brief.content = result["content"]
            brief.keywords = result["keywords"]
            
            # Commit happens at the end of the context manager
    
    return brief


async def find_users_with_retry(email_pattern: str) -> List[User]:
    """
    Find users with retry logic for handling transient database errors.
    
    Args:
        email_pattern: Email pattern to search for
        
    Returns:
        List of matching users
    """
    async def _find_users(email_pattern: str) -> List[User]:
        async with get_db_session() as session:
            query = select(User).where(User.email.like(f"%{email_pattern}%"))
            result = await session.execute(query)
            return list(result.scalars().all())
    
    # Use the retry wrapper
    return await with_transaction_retry(_find_users, email_pattern, max_retries=3)


async def process_brief_with_lock(brief_id: int) -> Optional[Brief]:
    """
    Process a brief with a distributed lock to prevent concurrent processing.
    
    Args:
        brief_id: ID of the brief to process
        
    Returns:
        Updated brief or None if lock couldn't be acquired
    """
    # Try to acquire a lock for this brief
    async with DatabaseLock("process_brief", str(brief_id)) as acquired:
        if not acquired:
            # Another process is already processing this brief
            return None
        
        # We have the lock, so we can safely process the brief
        try:
            # Try the real implementation first
            return await optimized_approach(brief_id)
        except ValueError:
            # If the brief doesn't exist, use the mock implementation
            await mock_optimized_approach(brief_id)
            # Return None since we don't have a real Brief object
            return None


# Mock implementation for demonstration purposes
async def mock_traditional_approach(brief_id: int):
    """Mock implementation of traditional approach for demonstration."""
    print(f"Traditional approach: Processing brief {brief_id}")
    print("  Step 1: Querying data (holding locks)")
    await asyncio.sleep(0.5)  # Simulate database query
    
    print("  Step 2: Processing data (still holding locks)")
    await asyncio.sleep(2.0)  # Simulate long processing
    
    print("  Step 3: Updating database (still holding locks)")
    await asyncio.sleep(0.5)  # Simulate database update
    
    print(f"Traditional approach completed for brief {brief_id}")


async def mock_optimized_approach(brief_id: int):
    """Mock implementation of optimized approach for demonstration."""
    print(f"Optimized approach: Processing brief {brief_id}")
    print("  Step 1: Querying data (holding locks)")
    await asyncio.sleep(0.5)  # Simulate database query
    print("  Step 1: Committing transaction (releasing locks)")
    
    print("  Step 2: Processing data (without holding locks)")
    await asyncio.sleep(2.0)  # Simulate long processing
    
    print("  Step 3: Opening new transaction for update (acquiring locks again)")
    await asyncio.sleep(0.5)  # Simulate database update
    print(f"Optimized approach completed for brief {brief_id}")

# Example usage
async def main():
    """Example usage of the optimized transaction patterns."""
    brief_id = 123  # Example brief ID
    
    # Traditional approach (holds locks for the entire operation)
    try:
        # Try the real implementation first
        try:
            brief = await traditional_approach(brief_id)
            print(f"Traditional approach completed: {brief.title}")
        except ValueError:
            # If the brief doesn't exist, use the mock implementation
            await mock_traditional_approach(brief_id)
    except Exception as e:
        print(f"Traditional approach failed: {str(e)}")
    
    # Optimized approach (releases locks early)
    try:
        await mock_optimized_approach(brief_id)
    except Exception as e:
        print(f"Optimized approach failed: {str(e)}")
    
    # Using retry logic
    try:
        users = await find_users_with_retry("example.com")
        print(f"Found {len(users)} users with retry logic")
    except Exception as e:
        print(f"Find users with retry failed: {str(e)}")
    
    # Using distributed lock
    try:
        brief = await process_brief_with_lock(brief_id)
        if brief:
            print(f"Processed brief with lock: {brief_id}")
        else:
            print("Brief is already being processed by another worker")
    except Exception as e:
        print(f"Process brief with lock failed: {str(e)}")


if __name__ == "__main__":
    asyncio.run(main())