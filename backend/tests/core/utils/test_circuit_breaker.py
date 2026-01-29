"""Tests for circuit breaker implementation.

Tests cover:
- CircuitState enum values
- CircuitBreaker initialization and configuration
- State transitions (CLOSED → OPEN → HALF_OPEN → CLOSED)
- Failure counting and threshold behavior
- Recovery and reset timeout behavior
- Async execution with success, failure, and timeout scenarios
- Class-level registry (get_instance, get_all_statuses)
- CircuitOpenError exception
"""

import asyncio
import time
from collections.abc import Generator
from typing import Any

import pytest
import pytest_asyncio

from src.app.core.utils.circuit_breaker import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
)


@pytest.fixture(autouse=True)
def clean_circuit_breaker_registry() -> Generator[None]:
    """Clean up circuit breaker registry before and after each test.

    This prevents test pollution from the class-level registry.
    """
    # Store original instances
    original_instances = CircuitBreaker._instances.copy()
    CircuitBreaker._instances.clear()

    yield

    # Restore original instances
    CircuitBreaker._instances.clear()
    CircuitBreaker._instances.update(original_instances)


@pytest.fixture
def circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker with default settings for testing."""
    return CircuitBreaker(
        name="test-circuit",
        failure_threshold=3,
        recovery_timeout=5,
        timeout=2.0,
        reset_timeout=10,
    )


@pytest_asyncio.fixture
async def async_success_func() -> Any:
    """Create an async function that succeeds."""

    async def _success(*_args: Any, **_kwargs: Any) -> str:
        return "success"

    return _success


@pytest_asyncio.fixture
async def async_failure_func() -> Any:
    """Create an async function that always fails."""

    async def _failure(*_args: Any, **_kwargs: Any) -> None:
        raise ValueError("Simulated failure")

    return _failure


@pytest_asyncio.fixture
async def async_slow_func() -> Any:
    """Create an async function that takes longer than timeout."""

    async def _slow(*_args: Any, **_kwargs: Any) -> str:
        await asyncio.sleep(10)  # Much longer than any reasonable timeout
        return "completed"

    return _slow


@pytest.mark.unit
class TestCircuitState:
    """Tests for CircuitState enum."""

    def test_circuit_state_values(self) -> None:
        """Test that CircuitState has expected values."""
        assert CircuitState.CLOSED.value == "CLOSED"
        assert CircuitState.OPEN.value == "OPEN"
        assert CircuitState.HALF_OPEN.value == "HALF_OPEN"

    def test_circuit_state_member_count(self) -> None:
        """Test that CircuitState has exactly 3 states."""
        assert len(CircuitState) == 3


@pytest.mark.unit
class TestCircuitBreakerInitialization:
    """Tests for CircuitBreaker initialization and configuration."""

    def test_init_default_values(self) -> None:
        """Test circuit breaker initialization with default values."""
        cb = CircuitBreaker(name="default-test")

        assert cb.name == "default-test"
        assert cb.failure_threshold == 5
        assert cb.recovery_timeout == 30
        assert cb.timeout == 30.0
        assert cb.reset_timeout == 60
        assert cb._state == CircuitState.CLOSED
        assert cb._failure_count == 0
        assert cb._last_failure_time == 0.0

    @pytest.mark.parametrize(
        ("name", "failure_threshold", "recovery_timeout", "timeout", "reset_timeout"),
        [
            ("test-1", 3, 10, 5.0, 30),
            ("test-2", 10, 60, 120.0, 300),
            ("test-3", 1, 1, 0.5, 5),
        ],
        ids=["low_thresholds", "high_thresholds", "minimal_values"],
    )
    def test_init_custom_values(
        self,
        name: str,
        failure_threshold: int,
        recovery_timeout: int,
        timeout: float,
        reset_timeout: int,
    ) -> None:
        """Test circuit breaker initialization with custom values."""
        cb = CircuitBreaker(
            name=name,
            failure_threshold=failure_threshold,
            recovery_timeout=recovery_timeout,
            timeout=timeout,
            reset_timeout=reset_timeout,
        )

        assert cb.name == name
        assert cb.failure_threshold == failure_threshold
        assert cb.recovery_timeout == recovery_timeout
        assert cb.timeout == timeout
        assert cb.reset_timeout == reset_timeout

    def test_init_registers_instance(self) -> None:
        """Test that initialization registers instance in class registry."""
        cb = CircuitBreaker(name="registry-test")

        assert "registry-test" in CircuitBreaker._instances
        assert CircuitBreaker._instances["registry-test"] is cb


@pytest.mark.unit
class TestCircuitBreakerRegistry:
    """Tests for CircuitBreaker class-level registry methods."""

    def test_get_instance_existing(self) -> None:
        """Test getting an existing circuit breaker instance."""
        cb = CircuitBreaker(name="get-test")
        result = CircuitBreaker.get_instance("get-test")

        assert result is cb

    def test_get_instance_non_existing_returns_none(self) -> None:
        """Test getting a non-existing instance returns None."""
        result = CircuitBreaker.get_instance("non-existing")

        assert result is None

    def test_get_all_statuses_empty_registry(self) -> None:
        """Test getting statuses when no circuit breakers exist."""
        result = CircuitBreaker.get_all_statuses()

        assert result == {}

    def test_get_all_statuses_single_breaker(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test getting statuses with single circuit breaker."""
        result = CircuitBreaker.get_all_statuses()

        assert circuit_breaker.name in result
        status = result["test-circuit"]
        assert status["state"] == "CLOSED"
        assert status["failure_count"] == 0
        assert status["last_failure_time"] == 0.0
        assert status["recovery_timeout"] == 5
        assert status["failure_threshold"] == 3

    def test_get_all_statuses_multiple_breakers(self) -> None:
        """Test getting statuses with multiple circuit breakers."""
        _cb1 = CircuitBreaker(name="breaker-1", failure_threshold=3)
        _cb2 = CircuitBreaker(name="breaker-2", failure_threshold=5)

        result = CircuitBreaker.get_all_statuses()

        assert len(result) == 2
        assert "breaker-1" in result
        assert "breaker-2" in result
        assert result["breaker-1"]["failure_threshold"] == 3
        assert result["breaker-2"]["failure_threshold"] == 5


@pytest.mark.unit
class TestCircuitBreakerStateProperty:
    """Tests for CircuitBreaker state property and transitions."""

    def test_state_initial_closed(self, circuit_breaker: CircuitBreaker) -> None:
        """Test that initial state is CLOSED."""
        assert circuit_breaker.state == CircuitState.CLOSED

    def test_state_remains_closed_when_closed(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that CLOSED state remains unchanged on property access."""
        _ = circuit_breaker.state  # Access property
        assert circuit_breaker._state == CircuitState.CLOSED

    def test_state_transitions_to_half_open_after_recovery_timeout(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that OPEN state transitions to HALF_OPEN after recovery timeout."""
        circuit_breaker._state = CircuitState.OPEN
        circuit_breaker._last_failure_time = time.time() - 10  # 10 seconds ago, > recovery_timeout (5)

        result = circuit_breaker.state

        assert result == CircuitState.HALF_OPEN
        assert circuit_breaker._state == CircuitState.HALF_OPEN

    def test_state_remains_open_before_recovery_timeout(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that OPEN state remains OPEN before recovery timeout."""
        circuit_breaker._state = CircuitState.OPEN
        circuit_breaker._last_failure_time = time.time()  # Just now

        result = circuit_breaker.state

        assert result == CircuitState.OPEN
        assert circuit_breaker._state == CircuitState.OPEN

    def test_state_half_open_remains_half_open(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that HALF_OPEN state remains unchanged on property access."""
        circuit_breaker._state = CircuitState.HALF_OPEN

        result = circuit_breaker.state

        assert result == CircuitState.HALF_OPEN


@pytest.mark.unit
class TestCircuitBreakerFailureHandling:
    """Tests for CircuitBreaker failure counting and state transitions."""

    def test_increment_failure_increases_count(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that _increment_failure increases failure count."""
        circuit_breaker._increment_failure()

        assert circuit_breaker._failure_count == 1

    @pytest.mark.parametrize("failure_count", [1, 2, 3, 5])
    def test_increment_failure_multiple_times(
        self, circuit_breaker: CircuitBreaker, failure_count: int
    ) -> None:
        """Test incrementing failure count multiple times."""
        for _ in range(failure_count):
            circuit_breaker._increment_failure()

        assert circuit_breaker._failure_count == failure_count

    def test_increment_failure_opens_circuit_at_threshold(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that circuit opens when failure count reaches threshold."""
        for _ in range(circuit_breaker.failure_threshold):
            circuit_breaker._increment_failure()

        assert circuit_breaker._state == CircuitState.OPEN

    def test_increment_failure_does_not_open_before_threshold(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that circuit stays closed before reaching threshold."""
        for _ in range(circuit_breaker.failure_threshold - 1):
            circuit_breaker._increment_failure()

        assert circuit_breaker._state == CircuitState.CLOSED

    def test_increment_failure_updates_last_failure_time(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that _increment_failure updates last failure time."""
        before_time = time.time()
        circuit_breaker._increment_failure()
        after_time = time.time()

        assert before_time <= circuit_breaker._last_failure_time <= after_time

    def test_failure_count_resets_after_reset_timeout(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that failure count resets after reset_timeout."""
        circuit_breaker._failure_count = 2
        circuit_breaker._last_failure_time = time.time() - 15  # 15 seconds ago, > reset_timeout (10)

        circuit_breaker._increment_failure()

        # Count should have been reset to 0 then incremented to 1
        assert circuit_breaker._failure_count == 1


@pytest.mark.unit
class TestCircuitBreakerSuccessHandling:
    """Tests for CircuitBreaker success handling."""

    def test_handle_success_closes_circuit_from_half_open(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that success in HALF_OPEN state closes the circuit."""
        circuit_breaker._state = CircuitState.HALF_OPEN
        circuit_breaker._failure_count = 3

        circuit_breaker._handle_success()

        assert circuit_breaker._state == CircuitState.CLOSED
        assert circuit_breaker._failure_count == 0
        assert circuit_breaker._last_failure_time == 0

    def test_handle_success_no_effect_when_closed(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that success in CLOSED state has no effect."""
        circuit_breaker._failure_count = 2

        circuit_breaker._handle_success()

        # State unchanged, failure count unchanged
        assert circuit_breaker._state == CircuitState.CLOSED
        assert circuit_breaker._failure_count == 2

    def test_handle_success_no_effect_when_open(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test that success in OPEN state has no effect (shouldn't happen normally)."""
        circuit_breaker._state = CircuitState.OPEN
        circuit_breaker._failure_count = 3

        circuit_breaker._handle_success()

        # State unchanged
        assert circuit_breaker._state == CircuitState.OPEN
        assert circuit_breaker._failure_count == 3


@pytest.mark.unit
@pytest.mark.asyncio
class TestCircuitBreakerExecute:
    """Tests for CircuitBreaker.execute() async method."""

    async def test_execute_success_returns_result(
        self, circuit_breaker: CircuitBreaker, async_success_func: Any
    ) -> None:
        """Test successful execution returns function result."""
        result = await circuit_breaker.execute(async_success_func)

        assert result == "success"

    async def test_execute_success_does_not_increment_failure(
        self, circuit_breaker: CircuitBreaker, async_success_func: Any
    ) -> None:
        """Test successful execution does not increment failure count."""
        await circuit_breaker.execute(async_success_func)

        assert circuit_breaker._failure_count == 0

    async def test_execute_success_with_args(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test successful execution with positional and keyword arguments."""

        async def echo_func(a: int, b: int, c: int = 0) -> int:
            return a + b + c

        result = await circuit_breaker.execute(echo_func, 1, 2, c=3)

        assert result == 6

    async def test_execute_failure_increments_count(
        self, circuit_breaker: CircuitBreaker, async_failure_func: Any
    ) -> None:
        """Test that failure increments failure count."""
        with pytest.raises(Exception, match="Error in circuit"):
            await circuit_breaker.execute(async_failure_func)

        assert circuit_breaker._failure_count == 1

    async def test_execute_failure_wraps_exception(
        self, circuit_breaker: CircuitBreaker, async_failure_func: Any
    ) -> None:
        """Test that failure wraps exception with circuit info."""
        with pytest.raises(Exception, match="Error in circuit test-circuit: Simulated failure"):
            await circuit_breaker.execute(async_failure_func)

    async def test_execute_multiple_failures_opens_circuit(
        self, circuit_breaker: CircuitBreaker, async_failure_func: Any
    ) -> None:
        """Test that multiple failures open the circuit."""
        for _ in range(circuit_breaker.failure_threshold):
            with pytest.raises(Exception):
                await circuit_breaker.execute(async_failure_func)

        assert circuit_breaker._state == CircuitState.OPEN

    async def test_execute_raises_when_circuit_open(
        self, circuit_breaker: CircuitBreaker, async_success_func: Any
    ) -> None:
        """Test that execute raises when circuit is OPEN."""
        circuit_breaker._state = CircuitState.OPEN
        circuit_breaker._last_failure_time = time.time()  # Keep it open

        with pytest.raises(
            Exception,
            match=f"Circuit {circuit_breaker.name} is OPEN. Failing fast",
        ):
            await circuit_breaker.execute(async_success_func)

    async def test_execute_timeout_increments_failure(
        self, circuit_breaker: CircuitBreaker, async_slow_func: Any
    ) -> None:
        """Test that timeout increments failure count."""
        # Use a very short timeout for this test
        circuit_breaker.timeout = 0.1

        with pytest.raises(Exception, match="Timeout in circuit"):
            await circuit_breaker.execute(async_slow_func)

        assert circuit_breaker._failure_count == 1

    async def test_execute_allows_recovery_attempt_in_half_open(
        self, circuit_breaker: CircuitBreaker, async_success_func: Any
    ) -> None:
        """Test that HALF_OPEN state allows a recovery attempt."""
        circuit_breaker._state = CircuitState.HALF_OPEN

        result = await circuit_breaker.execute(async_success_func)

        assert result == "success"
        assert circuit_breaker._state == CircuitState.CLOSED

    async def test_execute_failure_in_half_open_reopens_circuit(
        self, circuit_breaker: CircuitBreaker, async_failure_func: Any
    ) -> None:
        """Test that failure in HALF_OPEN reopens the circuit."""
        circuit_breaker._state = CircuitState.HALF_OPEN
        circuit_breaker.failure_threshold = 1
        circuit_breaker._failure_count = 0

        with pytest.raises(Exception, match="Error in circuit"):
            await circuit_breaker.execute(async_failure_func)

        assert circuit_breaker._state == CircuitState.OPEN


@pytest.mark.unit
@pytest.mark.asyncio
class TestCircuitBreakerFullCycle:
    """Integration-style tests for complete circuit breaker lifecycle."""

    async def test_full_cycle_closed_to_open_to_half_open_to_closed(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test complete circuit breaker lifecycle."""
        # Verify initial state
        assert circuit_breaker.state == CircuitState.CLOSED

        # Generate failures to open circuit
        async def fail() -> None:
            raise ValueError("fail")

        for _ in range(circuit_breaker.failure_threshold):
            with pytest.raises(Exception):
                await circuit_breaker.execute(fail)

        assert circuit_breaker.state == CircuitState.OPEN

        # Simulate recovery timeout passing
        circuit_breaker._last_failure_time = time.time() - circuit_breaker.recovery_timeout - 1

        # State should transition to HALF_OPEN
        assert circuit_breaker.state == CircuitState.HALF_OPEN

        # Successful execution should close circuit
        async def succeed() -> str:
            return "ok"

        result = await circuit_breaker.execute(succeed)

        assert result == "ok"
        assert circuit_breaker.state == CircuitState.CLOSED
        assert circuit_breaker._failure_count == 0

    async def test_rapid_failures_open_circuit_quickly(self) -> None:
        """Test that rapid failures quickly open the circuit."""
        cb = CircuitBreaker(
            name="rapid-test",
            failure_threshold=2,
            recovery_timeout=60,
            timeout=5.0,
            reset_timeout=60,
        )

        async def fail() -> None:
            raise RuntimeError("rapid failure")

        # Two rapid failures should open circuit
        for _ in range(2):
            with pytest.raises(Exception):
                await cb.execute(fail)

        assert cb.state == CircuitState.OPEN

        # Third call should fail fast
        with pytest.raises(Exception, match="is OPEN"):
            await cb.execute(fail)

    async def test_sporadic_failures_do_not_open_circuit(self) -> None:
        """Test that failures with long gaps don't accumulate."""
        cb = CircuitBreaker(
            name="sporadic-test",
            failure_threshold=3,
            recovery_timeout=30,
            timeout=5.0,
            reset_timeout=5,  # Short reset timeout
        )

        async def fail() -> None:
            raise RuntimeError("sporadic failure")

        # First failure
        with pytest.raises(Exception):
            await cb.execute(fail)
        assert cb._failure_count == 1

        # Simulate reset timeout passing
        cb._last_failure_time = time.time() - 10

        # Second failure after reset (count should reset to 0 then increment to 1)
        with pytest.raises(Exception):
            await cb.execute(fail)
        assert cb._failure_count == 1  # Reset and then incremented

        # Circuit should still be closed
        assert cb.state == CircuitState.CLOSED


@pytest.mark.unit
class TestCircuitOpenError:
    """Tests for CircuitOpenError exception."""

    def test_circuit_open_error_is_exception(self) -> None:
        """Test that CircuitOpenError is an Exception subclass."""
        assert issubclass(CircuitOpenError, Exception)

    def test_circuit_open_error_can_be_raised(self) -> None:
        """Test that CircuitOpenError can be raised and caught."""
        with pytest.raises(CircuitOpenError):
            raise CircuitOpenError("Circuit is open")

    def test_circuit_open_error_message(self) -> None:
        """Test CircuitOpenError carries message."""
        error = CircuitOpenError("Test message")
        assert str(error) == "Test message"


@pytest.mark.unit
class TestCircuitBreakerConcurrency:
    """Tests for circuit breaker behavior under concurrent access."""

    @pytest.mark.asyncio
    async def test_concurrent_successful_calls(
        self, circuit_breaker: CircuitBreaker
    ) -> None:
        """Test concurrent successful calls don't interfere."""

        async def success(n: int) -> int:
            await asyncio.sleep(0.01)
            return n

        results = await asyncio.gather(*[
            circuit_breaker.execute(success, i) for i in range(5)
        ])

        assert results == [0, 1, 2, 3, 4]
        assert circuit_breaker._failure_count == 0

    @pytest.mark.asyncio
    async def test_concurrent_failures_open_circuit(self) -> None:
        """Test concurrent failures correctly open circuit."""
        cb = CircuitBreaker(
            name="concurrent-fail-test",
            failure_threshold=3,
            recovery_timeout=30,
            timeout=5.0,
            reset_timeout=60,
        )

        async def fail(n: int) -> None:
            await asyncio.sleep(0.01)
            raise ValueError(f"fail-{n}")

        # Run concurrent failures
        results = await asyncio.gather(*[
            cb.execute(fail, i) for i in range(5)
        ], return_exceptions=True)

        # All should have failed
        assert all(isinstance(r, Exception) for r in results)
        # Circuit should be open
        assert cb._state == CircuitState.OPEN


@pytest.mark.unit
class TestCircuitBreakerEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_zero_failure_threshold_opens_on_first_failure(self) -> None:
        """Test behavior with zero failure threshold (edge case)."""
        cb = CircuitBreaker(
            name="zero-threshold-test",
            failure_threshold=0,  # Opens immediately
            recovery_timeout=30,
            timeout=5.0,
            reset_timeout=60,
        )

        # Any failure should open circuit (0 >= 0)
        cb._increment_failure()

        assert cb._state == CircuitState.OPEN

    def test_single_failure_threshold(self) -> None:
        """Test circuit with threshold of 1."""
        cb = CircuitBreaker(
            name="single-threshold-test",
            failure_threshold=1,
            recovery_timeout=30,
            timeout=5.0,
            reset_timeout=60,
        )

        cb._increment_failure()

        assert cb._state == CircuitState.OPEN

    def test_very_short_recovery_timeout(self) -> None:
        """Test with very short recovery timeout."""
        cb = CircuitBreaker(
            name="short-recovery-test",
            failure_threshold=1,
            recovery_timeout=0,  # Immediate recovery
            timeout=5.0,
            reset_timeout=60,
        )

        cb._state = CircuitState.OPEN
        cb._last_failure_time = time.time() - 0.001

        # Should immediately transition to HALF_OPEN
        assert cb.state == CircuitState.HALF_OPEN

    @pytest.mark.asyncio
    async def test_execute_with_none_result(self) -> None:
        """Test execute correctly returns None results."""
        cb = CircuitBreaker(name="none-result-test")

        async def return_none() -> None:
            return None

        result = await cb.execute(return_none)

        assert result is None

    def test_multiple_circuits_with_same_name_overwrite(self) -> None:
        """Test that creating circuit with existing name overwrites in registry."""
        cb1 = CircuitBreaker(name="duplicate-test")
        cb2 = CircuitBreaker(name="duplicate-test")

        assert CircuitBreaker.get_instance("duplicate-test") is cb2
        assert CircuitBreaker.get_instance("duplicate-test") is not cb1
