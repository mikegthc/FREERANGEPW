"""Tests for GoogleService initialization."""

from typing import Any

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.google_service import GoogleService


class TestGoogleServiceInitialization:
    """Tests for GoogleService.__init__ method."""

    def test_init_without_worker_ctx_creates_circuit_breaker(self) -> None:
        """Service creates circuit breaker when no worker_ctx provided."""
        service = GoogleService(worker_ctx=None)

        assert service.circuit_breaker is not None
        assert service.circuit_breaker.name == "gsc-api"
        assert service.circuit_breaker.failure_threshold == 3
        assert service.circuit_breaker.recovery_timeout == 120
        assert service.circuit_breaker.timeout == 90.0

    def test_init_with_empty_worker_ctx_does_not_store_circuit_breaker(self) -> None:
        """Empty dict is falsy in Python, so circuit breaker is not stored."""
        worker_ctx: dict[str, Any] = {}

        service = GoogleService(worker_ctx=worker_ctx)

        # Empty dict is falsy, so the check `if worker_ctx:` fails
        assert "gsc_circuit" not in worker_ctx
        assert service.circuit_breaker is not None
        assert service.circuit_breaker.name == "gsc-api"

    def test_init_with_non_empty_worker_ctx_stores_circuit_breaker(self) -> None:
        """Service stores circuit breaker in non-empty worker_ctx."""
        worker_ctx: dict[str, Any] = {"other_key": "value"}

        service = GoogleService(worker_ctx=worker_ctx)

        assert worker_ctx["gsc_circuit"] is service.circuit_breaker
        assert service.circuit_breaker.name == "gsc-api"

    def test_init_with_existing_circuit_breaker_reuses_it(
        self, closed_circuit_breaker: CircuitBreaker
    ) -> None:
        """Service reuses existing circuit breaker from worker_ctx."""
        worker_ctx: dict[str, Any] = {"gsc_circuit": closed_circuit_breaker}

        service = GoogleService(worker_ctx=worker_ctx)

        assert service.circuit_breaker is closed_circuit_breaker

    def test_circuit_breaker_configuration_matches_expected_values(self) -> None:
        """Circuit breaker is configured with correct GSC-specific values."""
        service = GoogleService(worker_ctx=None)

        assert service.circuit_breaker is not None
        assert service.circuit_breaker.name == "gsc-api"
        assert service.circuit_breaker.failure_threshold == 3
        assert service.circuit_breaker.recovery_timeout == 120
        assert service.circuit_breaker.timeout == 90.0

    @pytest.mark.parametrize(
        "worker_ctx_input",
        [
            None,
            {},
        ],
        ids=["none", "empty_dict"],
    )
    def test_init_creates_circuit_breaker_for_various_worker_ctx_values(
        self, worker_ctx_input: dict[str, Any] | None
    ) -> None:
        """Service creates circuit breaker for None or empty worker_ctx."""
        service = GoogleService(worker_ctx=worker_ctx_input)

        assert service.circuit_breaker is not None
        assert service.circuit_breaker.name == "gsc-api"
