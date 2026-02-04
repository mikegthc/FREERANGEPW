"""Tests for RAGService.retrieve() and helper methods."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.app.services.rag_service import RAGService

from .conftest import MockPaginator, make_kb_list_response, make_retrieve_response


@pytest.mark.unit
@pytest.mark.asyncio
class TestResolveKbToUse:
    """Tests for RAGService.resolve_kb_to_use() method."""

    async def test_resolve_kb_to_use_returns_kb_from_ai_response(
        self,
        rag_service: RAGService,
        mock_ai_service: MagicMock,
    ) -> None:
        """Test resolve_kb_to_use returns KB name chosen by AI."""
        await rag_service._kb_registry.refresh()

        result = await rag_service.resolve_kb_to_use("insurance query", mock_ai_service)

        assert result == "test-kb"

    async def test_resolve_kb_to_use_returns_none_for_invalid_kb_name(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test resolve_kb_to_use returns None when AI returns invalid KB name."""
        await rag_service._kb_registry.refresh()

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "invalid-kb-name"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        result = await rag_service.resolve_kb_to_use("query", mock_ai_service)

        assert result is None

    async def test_resolve_kb_to_use_returns_none_when_no_kbs_exist(
        self,
        mock_aioboto3_session: MagicMock,
        mock_langfuse_client: MagicMock,
        mock_bedrock_agent_client: MagicMock,
        mock_ai_service: MagicMock,
    ) -> None:
        """Test resolve_kb_to_use returns None when no KBs are available."""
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

            result = await service.resolve_kb_to_use("query", mock_ai_service)

            assert result is None


@pytest.mark.unit
@pytest.mark.asyncio
class TestRewriteQueryForRag:
    """Tests for RAGService.rewrite_query_for_rag() method."""

    async def test_rewrite_query_returns_list_of_queries(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test rewrite_query_for_rag returns list of rewritten queries."""
        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "rewritten query 1\nrewritten query 2\nrewritten query 3"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        result = await rag_service.rewrite_query_for_rag("original query", mock_ai_service)

        assert result == ["rewritten query 1", "rewritten query 2", "rewritten query 3"]

    async def test_rewrite_query_handles_empty_response(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test rewrite_query_for_rag handles empty AI response."""
        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = None
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        result = await rag_service.rewrite_query_for_rag("query", mock_ai_service)

        assert result == []

    async def test_rewrite_query_strips_whitespace_and_empty_lines(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test rewrite_query_for_rag strips whitespace and removes empty lines."""
        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "  query one  \n\n  query two\n   \nquery three  "
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        result = await rag_service.rewrite_query_for_rag("original", mock_ai_service)

        assert result == ["query one", "query two", "query three"]


@pytest.mark.unit
@pytest.mark.asyncio
class TestRetrieve:
    """Tests for RAGService.retrieve() method."""

    async def test_retrieve_returns_deduplicated_sorted_results(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve returns deduplicated results sorted by score."""
        await rag_service._kb_registry.refresh()

        mock_bedrock_runtime_client.retrieve = AsyncMock(
            return_value=make_retrieve_response(
                [
                    {"score": 0.7, "text": "Low score result"},
                    {"score": 0.95, "text": "High score result"},
                ]
            )
        )

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "test-kb"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        with patch.object(
            rag_service,
            "rewrite_query_for_rag",
            return_value=["rewritten query"],
        ):
            results = await rag_service.retrieve("original query", mock_ai_service)

        assert results == [
            {"score": 0.95, "text": "High score result"},
            {"score": 0.7, "text": "Low score result"},
        ]

    async def test_retrieve_raises_value_error_when_no_suitable_kb(
        self,
        rag_service: RAGService,
    ) -> None:
        """Test retrieve raises ValueError when no suitable KB is found."""
        await rag_service._kb_registry.refresh()

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "invalid-kb"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        with pytest.raises(ValueError, match="No suitable knowledge base found for the query"):
            await rag_service.retrieve("query", mock_ai_service)

    async def test_retrieve_handles_partial_subquery_failures(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve continues with successful subqueries when some fail."""
        await rag_service._kb_registry.refresh()

        call_count = 0

        async def mock_retrieve(*args: Any, **kwargs: Any) -> dict[str, Any]:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("First subquery failed")
            return make_retrieve_response([{"score": 0.8, "text": "Success result"}])

        mock_bedrock_runtime_client.retrieve = mock_retrieve

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "test-kb"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        with patch.object(
            rag_service,
            "rewrite_query_for_rag",
            return_value=["query1", "query2"],
        ):
            results = await rag_service.retrieve("original", mock_ai_service)

        assert results == [{"score": 0.8, "text": "Success result"}]

    async def test_retrieve_returns_empty_when_all_subqueries_fail(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve returns empty list when all subqueries fail."""
        await rag_service._kb_registry.refresh()

        mock_bedrock_runtime_client.retrieve = AsyncMock(
            side_effect=Exception("All queries fail")
        )

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "test-kb"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        with patch.object(
            rag_service,
            "rewrite_query_for_rag",
            return_value=["query1", "query2"],
        ):
            results = await rag_service.retrieve("original", mock_ai_service)

        assert results == []

    async def test_retrieve_deduplicates_results_from_multiple_queries(
        self,
        rag_service: RAGService,
        mock_bedrock_runtime_client: MagicMock,
    ) -> None:
        """Test retrieve deduplicates identical results from multiple subqueries."""
        await rag_service._kb_registry.refresh()

        call_count = 0

        async def mock_retrieve(*args: Any, **kwargs: Any) -> dict[str, Any]:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return make_retrieve_response(
                    [
                        {"score": 0.9, "text": "Duplicate text"},
                        {"score": 0.8, "text": "Unique from query 1"},
                    ]
                )
            return make_retrieve_response(
                [
                    {"score": 0.95, "text": "Duplicate text"},
                    {"score": 0.7, "text": "Unique from query 2"},
                ]
            )

        mock_bedrock_runtime_client.retrieve = mock_retrieve

        mock_ai_service = MagicMock()
        mock_response = MagicMock()
        mock_choice = MagicMock()
        mock_message = MagicMock()
        mock_message.content = "test-kb"
        mock_choice.message = mock_message
        mock_response.choices = [mock_choice]
        mock_ai_service.create_chat_completion = AsyncMock(return_value=mock_response)

        with patch.object(
            rag_service,
            "rewrite_query_for_rag",
            return_value=["query1", "query2"],
        ):
            results = await rag_service.retrieve("original", mock_ai_service)

        texts = [r["text"] for r in results]
        assert texts.count("Duplicate text") == 1

        duplicate_result = next(r for r in results if r["text"] == "Duplicate text")
        assert duplicate_result["score"] == 0.95
