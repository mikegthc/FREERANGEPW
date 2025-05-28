"""
Database transaction utilities for optimized transaction management.

This module provides context managers for different transaction patterns,
including optimized patterns for long-running operations where database
locks should be released as early as possible.

Usage:
    # For long operations that don't need a single transaction
    async with get_db_session() as session:
        # Step 1: Query data
        brief = await session.get(Brief, brief_id)
        await session.commit()  # Release locks early

        # Step 2: Process data (without holding DB locks)
        result = process_data(brief)

        # Step 3: Only open a transaction when ready to write
        async with session.begin():
            brief.status = "processing"
            brief.brief_metadata = result
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from types import TracebackType
from typing import Any, Optional, TypeVar, cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.db.database import async_session

T = TypeVar("T")


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for getting a database session.

    This is a simple wrapper around async_session that ensures the session
    is properly closed even if an exception occurs.

    Yields:
        AsyncSession: Database session
    """
    session = async_session()
    try:
        yield session
    finally:
        await session.close()


@asynccontextmanager
async def db_transaction() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for a database transaction.

    This creates a session and begins a transaction that will be automatically
    committed on success or rolled back on exception.

    Yields:
        AsyncSession: Database session with active transaction
    """
    async with get_db_session() as session:
        async with session.begin():
            yield session


@asynccontextmanager
async def optimized_transaction_pattern() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for an optimized transaction pattern.

    This pattern is useful for long-running operations where you want to:
    1. Query data and release locks early
    2. Process data without holding locks
    3. Open a new transaction only when ready to write

    The session is the same throughout, but transactions are opened and closed
    as needed to minimize lock contention.

    Yields:
        AsyncSession: Database session (not in a transaction by default)
    """
    async with get_db_session() as session:
        # Session is yielded without an active transaction
        # The caller should use session.begin() when needed
        yield session


class DatabaseLock:
    """
    Distributed lock using the database.

    This provides a way to acquire a named lock across multiple processes
    or servers, using the database as the synchronization mechanism.

    Usage:
        async with DatabaseLock("process_brief", brief_id) as acquired:
            if acquired:
                # Do work that requires exclusive access
                pass
    """

    _locks: dict[str, asyncio.Lock] = {}
    _lock_creation_lock = asyncio.Lock()

    def __init__(self, lock_name: str, resource_id: Optional[str] = None):
        """
        Initialize a new DatabaseLock.

        Args:
            lock_name: Name of the lock
            resource_id: Optional resource identifier to make the lock more specific
        """
        self.lock_name = lock_name
        self.resource_id = resource_id
        self.full_lock_name = f"{lock_name}:{resource_id}" if resource_id else lock_name
        self._acquired = False

    async def __aenter__(self) -> bool:
        """
        Acquire the lock.

        Returns:
            bool: True if the lock was acquired, False otherwise
        """
        # Get or create the in-process lock
        async with DatabaseLock._lock_creation_lock:
            if self.full_lock_name not in DatabaseLock._locks:
                DatabaseLock._locks[self.full_lock_name] = asyncio.Lock()

        # Acquire the in-process lock
        in_process_lock = DatabaseLock._locks[self.full_lock_name]
        await in_process_lock.acquire()

        try:
            # Try to acquire the database lock
            async with db_transaction() as session:
                # Use advisory locks in PostgreSQL
                # https://www.postgresql.org/docs/current/explicit-locking.html#ADVISORY-LOCKS
                result = await session.execute(
                    text("SELECT pg_try_advisory_xact_lock(hashtext(:lock_name))"), {"lock_name": self.full_lock_name}
                )
                self._acquired = result.scalar_one()
                return self._acquired
        except Exception:
            # If anything goes wrong, release the in-process lock
            in_process_lock.release()
            raise

    async def __aexit__(
        self, exc_type: Optional[type[BaseException]], exc_val: Optional[BaseException], exc_tb: Optional[TracebackType]
    ) -> None:
        """Release the lock."""
        # The database lock is automatically released at the end of the transaction
        # We just need to release the in-process lock
        in_process_lock = DatabaseLock._locks[self.full_lock_name]
        in_process_lock.release()


async def with_transaction_retry(
    func: Callable[..., Awaitable[T]], *args: Any, max_retries: int = 3, retry_delay: float = 0.5, **kwargs: Any
) -> T:
    """
    Execute a function with transaction retry logic.

    This is useful for functions that may fail due to concurrent updates
    or temporary database issues.

    Args:
        func: Async function to execute
        *args: Positional arguments for the function
        max_retries: Maximum number of retry attempts
        retry_delay: Delay between retries in seconds
        **kwargs: Keyword arguments for the function

    Returns:
        The result of the function

    Raises:
        Exception: The last exception encountered if all retries fail
    """
    last_error = None

    for attempt in range(max_retries):
        try:
            result = await func(*args, **kwargs)
            return cast(T, result)
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                # Add jitter to retry delay to prevent thundering herd
                jitter = retry_delay * 0.2 * (2 * asyncio.get_event_loop().time() % 1 - 1)
                await asyncio.sleep(retry_delay + jitter)
                retry_delay *= 2  # Exponential backoff

    # If we get here, all retries failed
    assert last_error is not None
    raise last_error
