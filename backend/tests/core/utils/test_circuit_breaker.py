"""Tests for the circuit breaker implementation."""
import asyncio
import pytest
from unittest.mock import AsyncMock, patch
from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState


@pytest.fixture
def circuit_breaker():
    """Create a circuit breaker instance for testing."""
    return CircuitBreaker(
        name="test-circuit",
        failure_threshold=2,
        recovery_timeout=1,
        timeout=0.1
    )


async def test_successful_execution(circuit_breaker):
    """Test successful execution through the circuit breaker."""
    mock_func = AsyncMock(return_value="success")
    result = await circuit_breaker.execute(mock_func, "arg1", kwarg1="value1")
    
    assert result == "success"
    assert circuit_breaker.state == CircuitState.CLOSED
    assert circuit_breaker._failure_count == 0


async def test_circuit_opens_after_failures(circuit_breaker):
    """Test that circuit opens after threshold failures."""
    mock_func = AsyncMock(side_effect=Exception("test error"))
    
    # First failure
    with pytest.raises(Exception):
        await circuit_breaker.execute(mock_func)
    assert circuit_breaker.state == CircuitState.CLOSED
    
    # Second failure - should open circuit
    with pytest.raises(Exception):
        await circuit_breaker.execute(mock_func)
    assert circuit_breaker.state == CircuitState.OPEN


async def test_circuit_remains_open(circuit_breaker):
    """Test that circuit remains open during recovery period."""
    mock_func = AsyncMock(side_effect=Exception("test error"))
    
    # Cause circuit to open
    for _ in range(2):
        with pytest.raises(Exception):
            await circuit_breaker.execute(mock_func)
    
    # Attempt call while circuit is open
    with pytest.raises(Exception) as exc_info:
        await circuit_breaker.execute(mock_func)
    assert "Circuit test-circuit is OPEN" in str(exc_info.value)


async def test_circuit_half_open_after_timeout(circuit_breaker):
    """Test transition to half-open state after recovery timeout."""
    mock_func = AsyncMock(side_effect=Exception("test error"))
    
    # Open the circuit
    for _ in range(2):
        with pytest.raises(Exception):
            await circuit_breaker.execute(mock_func)
    
    # Wait for recovery timeout
    await asyncio.sleep(1.1)
    
    # Circuit should be half-open
    assert circuit_breaker.state == CircuitState.HALF_OPEN


async def test_circuit_closes_after_success_in_half_open(circuit_breaker):
    """Test that circuit closes after successful execution in half-open state."""
    mock_func = AsyncMock(side_effect=[Exception("error"), Exception("error"), "success"])
    
    # Open the circuit
    for _ in range(2):
        with pytest.raises(Exception):
            await circuit_breaker.execute(mock_func)
    
    # Wait for recovery timeout
    await asyncio.sleep(1.1)
    
    # Successful call in half-open state
    result = await circuit_breaker.execute(mock_func)
    
    assert result == "success"
    assert circuit_breaker.state == CircuitState.CLOSED


async def test_timeout_handling(circuit_breaker):
    """Test that timeouts are handled correctly."""
    async def slow_function():
        await asyncio.sleep(0.2)
        return "success"
    
    with pytest.raises(Exception) as exc_info:
        await circuit_breaker.execute(slow_function)
    assert "Timeout in circuit test-circuit" in str(exc_info.value)


async def test_failure_count_reset(circuit_breaker):
    """Test that failure count resets after reset_timeout."""
    mock_func = AsyncMock(side_effect=Exception("test error"))
    
    # First failure
    with pytest.raises(Exception):
        await circuit_breaker.execute(mock_func)
    
    # Wait for reset timeout
    await asyncio.sleep(circuit_breaker.reset_timeout + 0.1)
    
    # Failure count should be reset
    with pytest.raises(Exception):
        await circuit_breaker.execute(mock_func)
    assert circuit_breaker.state == CircuitState.CLOSED  # Still closed after single failure 