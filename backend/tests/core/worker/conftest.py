"""Test fixtures for worker tests.

This module provides fixtures specific to testing worker utilities and tasks.
"""

from unittest.mock import Mock

import pytest
from arq.jobs import Job
from fakeredis.aioredis import FakeRedis


@pytest.fixture
def mock_arq_job() -> Mock:
    """Create a mock ARQ Job for testing job-related functions.

    Returns a Mock with Job spec and a default job_id.
    """
    job = Mock(spec=Job)
    job.job_id = "test-job-123"
    return job


@pytest.fixture
def mock_request_with_redis(redis_client: FakeRedis) -> Mock:
    """Create mock FastAPI Request with Redis in app state.

    Args:
        redis_client: FakeRedis client fixture

    Returns a Mock request object with redis_client in app.state.arq_redis.
    """
    request: Mock = Mock()
    request.app.state.arq_redis = redis_client
    return request


@pytest.fixture
def mock_logger() -> Mock:
    """Create a mock logger for testing logging behavior.

    Returns a Mock logger with standard logging methods.
    """
    from logging import Logger

    logger: Mock = Mock(spec=Logger)
    return logger


@pytest.fixture
def mock_get_document_func() -> Mock:
    """Create a mock function for get_document_func parameter.

    Returns an AsyncMock that can be configured to return a document or None.
    """
    from unittest.mock import AsyncMock

    return AsyncMock()
