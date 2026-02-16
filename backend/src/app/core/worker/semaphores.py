import asyncio
from types import TracebackType

from loguru import logger

# no usage of this file, consider deleting

# Centralized semaphore management
class SemaphoreManager:
    """Manages semaphores for controlling concurrency."""

    def __init__(self) -> None:
        self.semaphores: dict[str, asyncio.Semaphore] = {}

    def get(self, name: str, limit: int) -> asyncio.Semaphore:
        """Get or create a semaphore with specified limit."""
        if name not in self.semaphores:
            self.semaphores[name] = asyncio.Semaphore(limit)
            logger.debug(f"Created semaphore '{name}' with limit {limit}")
        return self.semaphores[name]


# Global instance
semaphore_manager = SemaphoreManager()


# Context manager for safe semaphore usage
class SemaphoreContext:
    """Context manager for safely acquiring and releasing semaphores."""

    def __init__(self, name: str, limit: int):
        self.name = name
        self.semaphore = semaphore_manager.get(name, limit)

    async def __aenter__(self) -> "SemaphoreContext":
        await self.semaphore.acquire()
        logger.debug(f"Acquired semaphore '{self.name}'")
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: TracebackType | None
    ) -> None:
        self.semaphore.release()
        logger.debug(f"Released semaphore '{self.name}'")
        if exc_type:
            logger.warning(f"Exception in semaphore context '{self.name}': {exc_val}")
