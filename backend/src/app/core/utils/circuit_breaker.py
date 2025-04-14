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
    CLOSED = "CLOSED"  # Normal operation, allowing requests
    OPEN = "OPEN"      # Circuit is open, failing fast
    HALF_OPEN = "HALF_OPEN"  # Testing if service is back


class CircuitBreaker:
    """
    Circuit breaker implementation for protecting against API failures.
    
    Attributes:
        name: Identifier for this circuit breaker instance
        failure_threshold: Number of failures before opening circuit
        recovery_timeout: Seconds to wait before attempting recovery
        timeout: Timeout for wrapped function calls
        reset_timeout: Seconds after which failure count resets
    """
    
    # Class-level registry of circuit breakers
    _instances: Dict[str, 'CircuitBreaker'] = {}
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        recovery_timeout: int = 30,
        timeout: float = 30.0,
        reset_timeout: int = 60
    ):
        """
        Initialize a new CircuitBreaker.
        
        Args:
            name: Identifier for this circuit breaker instance
            failure_threshold: Number of failures before opening circuit
            recovery_timeout: Seconds to wait before attempting recovery
            timeout: Timeout for wrapped function calls
            reset_timeout: Seconds after which failure count resets
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.timeout = timeout
        self.reset_timeout = reset_timeout
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = 0
        self._last_attempt_time = 0
        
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
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state, handling state transitions."""
        if self._state == CircuitState.OPEN:
            if time.time() - self._last_failure_time >= self.recovery_timeout:
                logger.info(f"Circuit {self.name} entering half-open state")
                self._state = CircuitState.HALF_OPEN
        return self._state
    
    def _increment_failure(self) -> None:
        """Record a failure, potentially opening the circuit."""
        current_time = time.time()
        
        # Reset failure count if enough time has passed
        if current_time - self._last_failure_time > self.reset_timeout:
            self._failure_count = 0
        
        self._failure_count += 1
        self._last_failure_time = current_time
        
        if self._failure_count >= self.failure_threshold:
            if self._state != CircuitState.OPEN:
                logger.warning(f"Circuit {self.name} opened after {self._failure_count} failures")
                self._state = CircuitState.OPEN
    
    def _handle_success(self) -> None:
        """Handle successful execution, potentially closing the circuit."""
        if self._state == CircuitState.HALF_OPEN:
            logger.info(f"Circuit {self.name} closed after successful recovery")
            self._state = CircuitState.CLOSED
            self._failure_count = 0
            self._last_failure_time = 0
    
    async def execute(self, func: Callable, *args: Any, **kwargs: Any) -> Any:
        """
        Execute the wrapped function with circuit breaker protection.
        
        Args:
            func: The async function to execute
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func
            
        Returns:
            The result of func(*args, **kwargs)
            
        Raises:
            Exception: If circuit is open or if func raises an exception
        """
        current_state = self.state
        
        if current_state == CircuitState.OPEN:
            raise Exception(
                f"Circuit {self.name} is OPEN. "
                f"Failing fast. Will retry in {self.recovery_timeout} seconds"
            )
        
        try:
            # Add timeout to the function call
            result = await asyncio.wait_for(
                func(*args, **kwargs),
                timeout=self.timeout
            )
            self._handle_success()
            return result
            
        except asyncio.TimeoutError as e:
            self._increment_failure()
            raise Exception(f"Timeout in circuit {self.name}: {str(e)}")
            
        except Exception as e:
            self._increment_failure()
            raise Exception(f"Error in circuit {self.name}: {str(e)}")


class CircuitOpenError(Exception):
    """Exception raised when a circuit is open."""
    pass