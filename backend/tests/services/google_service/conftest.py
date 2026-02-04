"""Fixtures for GoogleService tests.

This module provides shared fixtures for all GoogleService test modules, including mock credentials and circuit breaker
states.
"""

import base64
import json
from typing import Any

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState


def make_gsc_credentials(
    project_id: str = "test-project",
    client_email: str = "test@test.iam.gserviceaccount.com",
    private_key: str = "test",
) -> str:
    """Create base64-encoded mock GSC credentials.

    Args:
        project_id: The GCP project id.
        client_email: The service account email.
        private_key: The RSA private key.

    Returns:
        Base64-encoded JSON credentials string.
    """
    creds = {
        "type": "service_account",
        "project_id": project_id,
        "private_key_id": "key123",
        "private_key": private_key,
        "client_email": client_email,
        "client_id": "123456789",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    return base64.b64encode(json.dumps(creds).encode()).decode()


def make_gsc_credentials_dict(
    project_id: str = "test-project",
    client_email: str = "test@test.iam.gserviceaccount.com",
    private_key: str = "test",
) -> dict[str, Any]:
    """Create mock GSC credentials as a dictionary.

    Args:
        project_id: The GCP project ID.
        client_email: The service account email.
        private_key: The RSA private key.

    Returns:
        Credentials dictionary.
    """
    return {
        "type": "service_account",
        "project_id": project_id,
        "private_key_id": "key123",
        "private_key": private_key,
        "client_email": client_email,
        "client_id": "123456789",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }


@pytest.fixture
def valid_gsc_credentials() -> str:
    """Create valid base64-encoded GSC credentials."""
    return make_gsc_credentials()


@pytest.fixture
def valid_gsc_credentials_dict() -> dict[str, Any]:
    """Create valid GSC credentials as a dictionary."""
    return make_gsc_credentials_dict()


@pytest.fixture
def invalid_json_credentials() -> str:
    """Create base64-encoded string that is not valid JSON."""
    return base64.b64encode(b"not-valid-json").decode()


@pytest.fixture
def incomplete_credentials() -> str:
    """Create base64-encoded credentials missing required fields."""
    creds = {
        "type": "service_account",
        "project_id": "test-project",
        # Missing private_key, client_email, etc.
    }
    return base64.b64encode(json.dumps(creds).encode()).decode()


@pytest.fixture
def closed_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in CLOSED state."""
    cb = CircuitBreaker(
        name="test-gsc-closed",
        failure_threshold=3,
        recovery_timeout=120,
        timeout=90.0,
    )
    cb._state = CircuitState.CLOSED
    return cb


@pytest.fixture
def open_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in OPEN state."""
    cb = CircuitBreaker(
        name="test-gsc-open",
        failure_threshold=1,
        recovery_timeout=300,
        timeout=90.0,
    )
    cb._state = CircuitState.OPEN
    cb._last_failure_time = 999999999999.0
    return cb
