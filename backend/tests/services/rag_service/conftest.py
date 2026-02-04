"""Fixtures for RAGService tests.

This module provides shared fixtures for all RAGService test modules, including mocks for aioboto3 clients, langfuse,
and circuit breaker states.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.core.utils.circuit_breaker import CircuitBreaker, CircuitState
from src.app.services.rag_service import KnowledgeBaseRegistry, RAGService


def make_kb_list_response(
    knowledge_bases: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a Bedrock list_knowledge_bases response.

    Args:
        knowledge_bases: List of KB dicts with keys: knowledgeBaseId, name, status.

    Returns:
        Dict matching Bedrock API response structure.
    """
    if knowledge_bases is None:
        knowledge_bases = [
            {
                "knowledgeBaseId": "kb-12345678",
                "name": "test-kb",
                "status": "ACTIVE",
            },
            {
                "knowledgeBaseId": "kb-87654321",
                "name": "another-kb",
                "status": "ACTIVE",
            },
        ]

    return {"knowledgeBaseSummaries": knowledge_bases}


def make_retrieve_response(
    results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a Bedrock retrieve response.

    Args:
        results: List of result dicts with keys: score, text.

    Returns:
        Dict matching Bedrock API response structure.
    """
    if results is None:
        results = [
            {"score": 0.95, "text": "Result 1 content"},
            {"score": 0.87, "text": "Result 2 content"},
        ]

    return {
        "retrievalResults": [
            {"score": r["score"], "content": {"text": r["text"]}} for r in results
        ]
    }


class MockPaginator:
    """Mock paginator for list_knowledge_bases."""

    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self._pages = pages

    async def __aiter__(self) -> AsyncGenerator[dict[str, Any]]:
        for page in self._pages:
            yield page


@pytest.fixture
def mock_bedrock_agent_client() -> MagicMock:
    """Create a mock bedrock-agent client for KnowledgeBaseRegistry."""
    client = MagicMock()

    paginator = MagicMock()
    paginator.paginate = MagicMock(
        return_value=MockPaginator([make_kb_list_response()])
    )
    client.get_paginator = MagicMock(return_value=paginator)

    return client


@pytest.fixture
def mock_bedrock_runtime_client() -> MagicMock:
    """Create a mock bedrock-agent-runtime client for RAGService."""
    client = MagicMock()
    client.retrieve = AsyncMock(return_value=make_retrieve_response())
    return client


@pytest.fixture
def mock_aioboto3_session(
    mock_bedrock_agent_client: MagicMock,
    mock_bedrock_runtime_client: MagicMock,
) -> MagicMock:
    """Create a mock aioboto3.Session with both clients."""
    session = MagicMock()

    @asynccontextmanager
    async def mock_client(service_name: str = "", **kwargs: Any) -> AsyncGenerator[MagicMock]:
        if service_name == "bedrock-agent":
            yield mock_bedrock_agent_client
        else:
            yield mock_bedrock_runtime_client

    session.client = mock_client
    return session


@pytest.fixture
def mock_langfuse_prompt() -> MagicMock:
    """Create a mock langfuse prompt."""
    prompt = MagicMock()
    prompt.get_langchain_prompt = MagicMock(return_value="Test prompt: {{ query }}")
    return prompt


@pytest.fixture
def mock_langfuse_client(mock_langfuse_prompt: MagicMock) -> MagicMock:
    """Create a mock langfuse client."""
    client = MagicMock()
    client.get_prompt = MagicMock(return_value=mock_langfuse_prompt)
    return client


@pytest.fixture
def mock_ai_service() -> MagicMock:
    """Create a mock AIService for query rewriting."""
    from unittest.mock import MagicMock

    service = MagicMock()
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_message = MagicMock()
    mock_message.content = "test-kb"
    mock_choice.message = mock_message
    mock_response.choices = [mock_choice]
    service.create_chat_completion = AsyncMock(return_value=mock_response)
    return service


@pytest.fixture
def knowledge_base_registry(mock_aioboto3_session: MagicMock) -> KnowledgeBaseRegistry:
    """Create a KnowledgeBaseRegistry with mocked session."""
    registry = KnowledgeBaseRegistry(mock_aioboto3_session)
    return registry


@pytest.fixture
def rag_service(
    mock_aioboto3_session: MagicMock,
    mock_langfuse_client: MagicMock,
) -> RAGService:
    """Create a RAGService with mocked dependencies."""
    with (
        patch("src.app.services.rag_service.aioboto3.Session", return_value=mock_aioboto3_session),
        patch("src.app.services.rag_service.get_langfuse_client", return_value=mock_langfuse_client),
    ):
        service = RAGService()
        service._session = mock_aioboto3_session
        service._langfuse_client = mock_langfuse_client
        return service


@pytest.fixture
def rag_service_with_open_circuit(
    mock_aioboto3_session: MagicMock,
    mock_langfuse_client: MagicMock,
) -> RAGService:
    """Create a RAGService with circuit breaker in OPEN state."""
    with (
        patch("src.app.services.rag_service.aioboto3.Session", return_value=mock_aioboto3_session),
        patch("src.app.services.rag_service.get_langfuse_client", return_value=mock_langfuse_client),
    ):
        service = RAGService()
        service._session = mock_aioboto3_session
        service._langfuse_client = mock_langfuse_client
        service.circuit_breaker._state = CircuitState.OPEN
        service.circuit_breaker._last_failure_time = 999999999999.0
        return service


@pytest.fixture
def closed_circuit_breaker() -> CircuitBreaker:
    """Create a circuit breaker in CLOSED state."""
    cb = CircuitBreaker(
        name="test-rag-closed",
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
        name="test-rag-open",
        failure_threshold=1,
        recovery_timeout=300,
        timeout=90.0,
    )
    cb._state = CircuitState.OPEN
    cb._last_failure_time = 999999999999.0
    return cb
