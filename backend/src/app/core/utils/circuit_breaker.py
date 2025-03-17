"""
Circuit Breaker pattern implementation for handling external service failures.

This module provides a CircuitBreaker class that can be used to wrap external service
calls and prevent cascading failures when a service is experiencing issues.

Usage:
    circuit_breaker = CircuitBreaker("service-name")
    result = await circuit_breaker.execute(some_function, *args, **kwargs)
"""

import asyncio
import time
from enum import Enum
from typing import Any, Callable, Dict, Optional, TypeVar, Union, cast
from loguru import logger

T = TypeVar('T')


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "CLOSED"  # Normal operation, requests pass through
    OPEN = "OPEN"      # Circuit is open, requests fail fast
    HALF_OPEN = "HALF_OPEN"  # Testing if service is back online


class CircuitBreaker:
    """
    Circuit Breaker implementation for handling external service failures.
    
    Attributes:
        name: Name of the service being protected
        failure_threshold: Number of failures before opening circuit
        recovery_timeout: Seconds to wait before attempting recovery
        timeout: Seconds to wait for a response before timing out
        _state: Current state of the circuit
        _failure_count: Current count of consecutive failures
        _last_failure_time: Timestamp of the last failure
        _lock: Lock for thread safety
    """
    
    # Class-level registry of circuit breakers
    _instances: Dict[str, 'CircuitBreaker'] = {}
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
        timeout: int = 10
    ):
        """
        Initialize a new CircuitBreaker.
        
        Args:
            name: Name of the service being protected
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before attempting recovery
            timeout: Seconds to wait for a response before timing out
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.timeout = timeout
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._lock = asyncio.Lock()
        
        # Register this instance
        CircuitBreaker._instances[name] = self
        
        logger.info(f"Circuit breaker initialized for {name}")
    
    @classmethod
    def get_instance(cls, name: str) -> Optional['CircuitBreaker']:
        """Get a circuit breaker instance by name."""
        return cls._instances.get(name)
    
    @classmethod
    def get_all_statuses(cls) -> Dict[str, Dict[str, Union[str, int, float, None]]]:
        """Get status information for all circuit breakers."""
        return {
            name: {
                "state": cb._state.value,
                "failure_count": cb._failure_count,
                "last_failure_time": cb._last_failure_time,
                "recovery_timeout": cb.recovery_timeout,
                "failure_threshold": cb.failure_threshold
            }
            for name, cb in cls._instances.items()
        }
    
    async def execute(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> T:
        """
        Execute a function with circuit breaker protection.
        
        Args:
            func: The function to execute
            *args: Positional arguments to pass to the function
            **kwargs: Keyword arguments to pass to the function
            
        Returns:
            The result of the function call
            
        Raises:
            Exception: If the circuit is open or the function call fails
        """
        await self._check_state()
        
        try:
            # Set a timeout for the function call
            result = await asyncio.wait_for(
                func(*args, **kwargs),
                timeout=self.timeout
            )
            
            # Reset failure count on success
            if self._failure_count > 0:
                async with self._lock:
                    if self._state == CircuitState.HALF_OPEN:
                        await self._close()
                    self._failure_count = 0
            
            return cast(T, result)
            
        except Exception as e:
            await self._handle_failure(e)
            raise
    
    async def _check_state(self) -> None:
        """Check and potentially update the circuit state."""
        if self._state == CircuitState.OPEN:
            # Check if recovery timeout has elapsed
            if (self._last_failure_time is not None and 
                time.time() - self._last_failure_time >= self.recovery_timeout):
                async with self._lock:
                    if self._state == CircuitState.OPEN:
                        await self._half_open()
            else:
                # Circuit is open and recovery time hasn't elapsed
                raise CircuitOpenError(
                    f"Circuit for {self.name} is OPEN. Service unavailable."
                )
    
    async def _handle_failure(self, exception: Exception) -> None:
        """Handle a failure by incrementing counters and potentially opening the circuit."""
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            
            logger.warning(
                f"Circuit breaker {self.name} failure: {str(exception)}. "
                f"Count: {self._failure_count}/{self.failure_threshold}"
            )
            
            if (self._state == CircuitState.CLOSED and 
                self._failure_count >= self.failure_threshold):
                await self._open()
            elif self._state == CircuitState.HALF_OPEN:
                await self._open()
    
    async def _open(self) -> None:
        """Open the circuit."""
        self._state = CircuitState.OPEN
        logger.error(f"Circuit breaker {self.name} OPENED due to failures")
    
    async def _close(self) -> None:
        """Close the circuit."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        logger.info(f"Circuit breaker {self.name} CLOSED")
    
    async def _half_open(self) -> None:
        """Set circuit to half-open state to test recovery."""
        self._state = CircuitState.HALF_OPEN
        logger.info(f"Circuit breaker {self.name} HALF-OPEN, testing service")
    
    async def reset(self) -> None:
        """Manually reset the circuit breaker to closed state."""
        async with self._lock:
            await self._close()
    
    @property
    def state(self) -> CircuitState:
        """Get the current state of the circuit."""
        return self._state


class CircuitOpenError(Exception):
    """Exception raised when a circuit is open."""
    pass