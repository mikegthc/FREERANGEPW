"""Fixtures for AIService tests.

This module provides shared fixtures for all AIService test modules. Common fixtures (ai_service_mock_mode,
ai_service_real_mode, etc.) are defined in tests/fixtures/services.py and automatically available.
"""

from unittest.mock import MagicMock

import pytest
from openai.types.chat.chat_completion import (
    ChatCompletion,
    ChatCompletionMessage,
    Choice,
    CompletionUsage,
)
from openai.types.create_embedding_response import CreateEmbeddingResponse
from openai.types.create_embedding_response import Usage as EmbeddingUsage
from openai.types.embedding import Embedding

from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState

# Re-export URL constants and response builders from top-level fixtures
# so tests can import them from this conftest
from tests.fixtures.services import (
    OPENAI_API_BASE_URL,
    OPENAI_CHAT_COMPLETIONS_URL,
    OPENAI_EMBEDDINGS_URL,
    OPENAI_RESPONSES_URL,
    make_chat_completion_response,
    make_embedding_response,
    make_openai_error_response,
)

__all__ = [
    "OPENAI_API_BASE_URL",
    "OPENAI_CHAT_COMPLETIONS_URL",
    "OPENAI_EMBEDDINGS_URL",
    "OPENAI_RESPONSES_URL",
    "make_chat_completion_response",
    "make_embedding_response",
    "make_openai_error_response",
]


class AsyncMock(MagicMock):
    """Mock class that supports async calls."""

    async def __call__(self, *args, **kwargs):
        return super().__call__(*args, **kwargs)


@pytest.fixture
def mock_openai_client() -> MagicMock:
    """Create a mock AsyncOpenAI client."""
    client = MagicMock()
    client.chat = MagicMock()
    client.chat.completions = MagicMock()
    client.chat.completions.create = AsyncMock()
    client.embeddings = MagicMock()
    client.embeddings.create = AsyncMock()
    client.responses = MagicMock()
    client.responses.create = AsyncMock()
    return client


@pytest.fixture
def sample_chat_completion() -> ChatCompletion:
    """Create a sample ChatCompletion response."""
    return ChatCompletion(
        id="chatcmpl-test-123",
        object="chat.completion",
        created=1234567890,
        model="gpt-4o",
        choices=[
            Choice(
                message=ChatCompletionMessage(
                    role="assistant",
                    content="Test response content",
                ),
                finish_reason="stop",
                index=0,
            )
        ],
        usage=CompletionUsage(
            prompt_tokens=10,
            completion_tokens=20,
            total_tokens=30,
        ),
    )


@pytest.fixture
def sample_embedding_response() -> CreateEmbeddingResponse:
    """Create a sample embedding response."""
    return CreateEmbeddingResponse(
        data=[
            Embedding(
                index=0,
                embedding=[0.1] * 1536,
                object="embedding",
            )
        ],
        model="text-embedding-3-small",
        object="list",
        usage=EmbeddingUsage(prompt_tokens=5, total_tokens=5),
    )


@pytest.fixture
def closed_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in CLOSED state."""
    cb = CircuitBreaker(
        name="test-openai-closed",
        failure_threshold=5,
        recovery_timeout=30,
        timeout=60.0,
    )
    cb._state = CircuitState.CLOSED
    return cb


@pytest.fixture
def open_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in OPEN state."""
    cb = CircuitBreaker(
        name="test-openai-open",
        failure_threshold=1,
        recovery_timeout=300,
        timeout=60.0,
    )
    cb._state = CircuitState.OPEN
    cb._last_failure_time = 999999999999.0
    return cb


@pytest.fixture
def half_open_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in HALF_OPEN state."""
    cb = CircuitBreaker(
        name="test-openai-halfopen",
        failure_threshold=1,
        recovery_timeout=0,
        timeout=60.0,
    )
    cb._state = CircuitState.HALF_OPEN
    return cb


@pytest.fixture
def mock_chat_completion_for_insights() -> ChatCompletion:
    """Create a ChatCompletion response for insight generation tests."""
    return ChatCompletion(
        id="chatcmpl-insights-123",
        object="chat.completion",
        created=1234567890,
        model="gpt-4o",
        choices=[
            Choice(
                message=ChatCompletionMessage(
                    role="assistant",
                    content="## Content Analysis\n- Good structure\n- Clear headings",
                ),
                finish_reason="stop",
                index=0,
            )
        ],
        usage=CompletionUsage(
            prompt_tokens=100,
            completion_tokens=50,
            total_tokens=150,
        ),
    )
