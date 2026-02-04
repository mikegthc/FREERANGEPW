"""Tests for KnowledgeBaseRegistry class."""

from typing import Any
from unittest.mock import MagicMock

import pytest

from src.app.services.rag_service import KnowledgeBaseRegistry

from .conftest import MockPaginator, make_kb_list_response


@pytest.mark.unit
@pytest.mark.asyncio
class TestKnowledgeBaseRegistryRefresh:
    """Tests for KnowledgeBaseRegistry.refresh() method."""

    async def test_refresh_fetches_and_caches_active_kbs(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that refresh fetches and caches active knowledge bases."""
        await knowledge_base_registry.refresh()

        assert knowledge_base_registry._kb_by_name == {
            "test-kb": "kb-12345678",
            "another-kb": "kb-87654321",
        }

    async def test_refresh_clears_cache_before_refreshing(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that refresh clears existing cache before fetching new data."""
        knowledge_base_registry._kb_by_name = {"old-kb": "old-id"}

        await knowledge_base_registry.refresh()

        assert "old-kb" not in knowledge_base_registry._kb_by_name
        assert knowledge_base_registry._kb_by_name == {
            "test-kb": "kb-12345678",
            "another-kb": "kb-87654321",
        }

    async def test_refresh_skips_non_active_kbs(
        self,
        mock_aioboto3_session: MagicMock,
    ) -> None:
        """Test that refresh only caches ACTIVE knowledge bases."""
        mock_client = MagicMock()
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator(
                [
                    make_kb_list_response(
                        [
                            {"knowledgeBaseId": "kb-active", "name": "active-kb", "status": "ACTIVE"},
                            {"knowledgeBaseId": "kb-inactive", "name": "inactive-kb", "status": "INACTIVE"},
                            {"knowledgeBaseId": "kb-creating", "name": "creating-kb", "status": "CREATING"},
                        ]
                    )
                ]
            )
        )
        mock_client.get_paginator = MagicMock(return_value=paginator)
        mock_aioboto3_session.client = _create_mock_client(mock_client)

        registry = KnowledgeBaseRegistry(mock_aioboto3_session)
        await registry.refresh()

        assert registry._kb_by_name == {"active-kb": "kb-active"}

    async def test_refresh_handles_empty_results(
        self,
        mock_aioboto3_session: MagicMock,
    ) -> None:
        """Test that refresh handles empty knowledge base list."""
        mock_client = MagicMock()
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator([make_kb_list_response([])])
        )
        mock_client.get_paginator = MagicMock(return_value=paginator)
        mock_aioboto3_session.client = _create_mock_client(mock_client)

        registry = KnowledgeBaseRegistry(mock_aioboto3_session)
        await registry.refresh()

        assert registry._kb_by_name == {}

    async def test_refresh_handles_multiple_pages(
        self,
        mock_aioboto3_session: MagicMock,
    ) -> None:
        """Test that refresh handles paginated results."""
        mock_client = MagicMock()
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator(
                [
                    make_kb_list_response(
                        [{"knowledgeBaseId": "kb-page1", "name": "page1-kb", "status": "ACTIVE"}]
                    ),
                    make_kb_list_response(
                        [{"knowledgeBaseId": "kb-page2", "name": "page2-kb", "status": "ACTIVE"}]
                    ),
                ]
            )
        )
        mock_client.get_paginator = MagicMock(return_value=paginator)
        mock_aioboto3_session.client = _create_mock_client(mock_client)

        registry = KnowledgeBaseRegistry(mock_aioboto3_session)
        await registry.refresh()

        assert registry._kb_by_name == {
            "page1-kb": "kb-page1",
            "page2-kb": "kb-page2",
        }


@pytest.mark.unit
@pytest.mark.asyncio
class TestKnowledgeBaseRegistryGetId:
    """Tests for KnowledgeBaseRegistry.get_id() method."""

    async def test_get_id_returns_cached_id_for_known_name(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that get_id returns cached ID without refresh when name exists."""
        knowledge_base_registry._kb_by_name = {"cached-kb": "kb-cached-123"}

        result = await knowledge_base_registry.get_id("cached-kb")

        assert result == "kb-cached-123"

    async def test_get_id_refreshes_and_returns_id_for_unknown_name(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that get_id refreshes cache when name not found."""
        knowledge_base_registry._kb_by_name = {}

        result = await knowledge_base_registry.get_id("test-kb")

        assert result == "kb-12345678"

    async def test_get_id_returns_none_for_nonexistent_kb(
        self,
        mock_aioboto3_session: MagicMock,
    ) -> None:
        """Test that get_id returns None for non-existent KB after refresh."""
        mock_client = MagicMock()
        paginator = MagicMock()
        paginator.paginate = MagicMock(
            return_value=MockPaginator([make_kb_list_response([])])
        )
        mock_client.get_paginator = MagicMock(return_value=paginator)
        mock_aioboto3_session.client = _create_mock_client(mock_client)

        registry = KnowledgeBaseRegistry(mock_aioboto3_session)
        result = await registry.get_id("nonexistent-kb")

        assert result is None

    @pytest.mark.parametrize(
        ("input_name", "expected_id"),
        [
            ("TEST-KB", "kb-12345678"),
            ("Test-Kb", "kb-12345678"),
            ("test-kb", "kb-12345678"),
            ("ANOTHER-KB", "kb-87654321"),
        ],
    )
    async def test_get_id_is_case_insensitive(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
        input_name: str,
        expected_id: str,
    ) -> None:
        """Test that get_id performs case-insensitive lookup."""
        await knowledge_base_registry.refresh()

        result = await knowledge_base_registry.get_id(input_name)

        assert result == expected_id


@pytest.mark.unit
@pytest.mark.asyncio
class TestKnowledgeBaseRegistryGetAllKbNames:
    """Tests for KnowledgeBaseRegistry.get_all_kb_names() method."""

    async def test_get_all_kb_names_returns_cached_names(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that get_all_kb_names returns all cached KB names."""
        knowledge_base_registry._kb_by_name = {
            "kb-one": "id-1",
            "kb-two": "id-2",
            "kb-three": "id-3",
        }

        result = await knowledge_base_registry.get_all_kb_names()

        assert sorted(result) == ["kb-one", "kb-three", "kb-two"]

    async def test_get_all_kb_names_auto_refreshes_when_cache_empty(
        self,
        knowledge_base_registry: KnowledgeBaseRegistry,
    ) -> None:
        """Test that get_all_kb_names refreshes cache when empty."""
        knowledge_base_registry._kb_by_name = {}

        result = await knowledge_base_registry.get_all_kb_names()

        assert sorted(result) == ["another-kb", "test-kb"]


def _create_mock_client(client: MagicMock) -> Any:
    """Create an async context manager that yields the mock client."""
    from collections.abc import AsyncGenerator
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def mock_client_cm(*args: Any, **kwargs: Any) -> AsyncGenerator[MagicMock]:
        yield client

    return mock_client_cm
