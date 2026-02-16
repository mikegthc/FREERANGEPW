"""Tests for RAGService.retrieve_rag() method."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.rag_service import RAGService

from .conftest import MockPaginator, make_kb_list_response, make_retrieve_response


@pytest.mark.unit
@pytest.mark.asyncio
class TestRetrieveRagSuccess:
    """Tests for successful retrieve_rag calls."""

    async def test_retrieve_rag_with_kb_name_returns_results(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag with KB name returns formatted results."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value=make_retrieve_response(
                [
                    {"score": 0.95, "text": "First result content"},
                    {"score": 0.87, "text": "Second result content"},
                ]
            )
        )
        await rag_service._kb_registry.refresh()

        results = await rag_service.retrieve_rag("test query", kb="test-kb")

        assert results == [
            {"score": 0.95, "text": "First result content"},
            {"score": 0.87, "text": "Second result content"},
        ]

    async def test_retrieve_rag_with_kb_id_bypasses_resolution(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag with 10-char KB ID bypasses name resolution."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value=make_retrieve_response(
                [{"score": 0.92, "text": "Direct ID result"}]
            )
        )

        results = await rag_service.retrieve_rag("test query", kb="0123456789")

        assert results == [{"score": 0.92, "text": "Direct ID result"}]
        mock_bedrock_runtime_client.retrieve.assert_called_once()
        call_kwargs = mock_bedrock_runtime_client.retrieve.call_args[1]
        assert call_kwargs["knowledgeBaseId"] == "0123456789"

    async def test_retrieve_rag_returns_empty_list_when_no_results(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag returns empty list when Bedrock returns no results."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value={"retrievalResults": []}
        )
        await rag_service._kb_registry.refresh()

        results = await rag_service.retrieve_rag("test query", kb="test-kb")

        assert results == []

    async def test_retrieve_rag_strips_whitespace_from_text(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag strips whitespace from result text."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value={
                "retrievalResults": [
                    {"score": 0.9, "content": {"text": "  Whitespace result  \n"}},
                ]
            }
        )
        await rag_service._kb_registry.refresh()

        results = await rag_service.retrieve_rag("query", kb="test-kb")

        assert results == [{"score": 0.9, "text": "Whitespace result"}]

    async def test_retrieve_rag_handles_missing_score(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag handles results without score."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value={
                "retrievalResults": [
                    {"content": {"text": "No score result"}},
                ]
            }
        )
        await rag_service._kb_registry.refresh()

        results = await rag_service.retrieve_rag("query", kb="test-kb")

        assert results == [{"score": None, "text": "No score result"}]


@pytest.mark.unit
@pytest.mark.asyncio
class TestRetrieveRagErrors:
    """Tests for retrieve_rag error handling."""

    async def test_retrieve_rag_raises_value_error_for_unknown_kb(
        self,
        mock_aioboto3_session: MagicMock,
        mock_langfuse_client: MagicMock,
        mock_bedrock_agent_client: MagicMock,
    ) -> None:
        """Test retrieve_rag raises ValueError when KB not found."""
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator([make_kb_list_response([])])
        )
        mock_bedrock_agent_client.get_paginator = MagicMock(return_value=paginator)

        with (
            patch("src.app.services.rag_service.aioboto3.Session", return_value=mock_aioboto3_session),
            patch("src.app.services.rag_service.get_langfuse_client", return_value=mock_langfuse_client),
        ):
            service = RAGService()
            service._session = mock_aioboto3_session
            service._langfuse_client = mock_langfuse_client

            with pytest.raises(ValueError, match="Knowledge base not found: 'nonexistent-kb'"):
                await service.retrieve_rag("query", kb="nonexistent-kb")

    async def test_retrieve_rag_returns_empty_list_on_circuit_open(
        self,
        rag_service_with_open_circuit: RAGService,
    ) -> None:
        """Test retrieve_rag returns empty list when circuit breaker is open."""
        await rag_service_with_open_circuit._kb_registry.refresh()

        results = await rag_service_with_open_circuit.retrieve_rag("query", kb="test-kb")

        assert results == []

    async def test_retrieve_rag_returns_empty_list_on_bedrock_error(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve_rag returns empty list on Bedrock API error."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            side_effect=Exception("Bedrock API error")
        )
        await rag_service._kb_registry.refresh()

        results = await rag_service.retrieve_rag("query", kb="test-kb")

        assert results == []


@pytest.mark.unit
@pytest.mark.asyncio
class TestRetrieveRagCircuitBreaker:
    """Tests for retrieve_rag circuit breaker integration."""

    async def test_retrieve_rag_uses_circuit_breaker_for_execution(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test that retrieve_rag executes through circuit breaker."""
        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value=make_retrieve_response([{"score": 0.8, "text": "CB result"}])
        )
        await rag_service._kb_registry.refresh()

        original_execute = rag_service.circuit_breaker.execute
        execute_called = False

        async def track_execute(func: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal execute_called
            execute_called = True
            return await original_execute(func, *args, **kwargs)

        with patch.object(rag_service.circuit_breaker, "execute", track_execute):

            results = await rag_service.retrieve_rag("query", kb="test-kb")

            assert execute_called
            assert results == [{"score": 0.8, "text": "CB result"}]


@pytest.mark.unit
@pytest.mark.asyncio
class TestResolveKbId:
    """Tests for RAGService.resolve_kb_id() method."""

    async def test_resolve_kb_id_returns_id_for_existing_kb(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test resolve_kb_id returns ID for existing KB name."""
        await rag_service._kb_registry.refresh()

        result = await rag_service.resolve_kb_id("test-kb")

        assert result == "kb-12345678"

    async def test_resolve_kb_id_returns_none_for_nonexistent_kb(
        self,
        mock_aioboto3_session: MagicMock,
        mock_langfuse_client: MagicMock,
        mock_bedrock_agent_client: MagicMock,
    ) -> None:
        """Test resolve_kb_id returns None for non-existent KB."""
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator([make_kb_list_response([])])
        )
        mock_bedrock_agent_client.get_paginator = MagicMock(return_value=paginator)

        with (
            patch("src.app.services.rag_service.aioboto3.Session", return_value=mock_aioboto3_session),
            patch("src.app.services.rag_service.get_langfuse_client", return_value=mock_langfuse_client),
        ):
            service = RAGService()
            service._session = mock_aioboto3_session
            service._langfuse_client = mock_langfuse_client

            result = await service.resolve_kb_id("nonexistent")

            assert result is None
