"""Tests for ProcessingStatusService class."""

import json
from collections.abc import Awaitable
from datetime import datetime
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest
from arq import ArqRedis

from src.app.services.processing_status_service import (
    ProcessingStatus,
    ProcessingStatusResponse,
    ProcessingStatusService,
)


class TestProcessingStatusToDict:
    """Tests for ProcessingStatus.to_dict method."""

    def test_to_dict_returns_all_fields_with_exact_values(self) -> None:
        """Returns dict with all fields matching instance attributes."""
        status = ProcessingStatus(
            brief_id=42,
            status="processing",
            progress=75.5,
            current_task="content_analysis",
            tasks={"serp_search": {"completed": True}},
            errors=[{"task": "task1", "error": "failed"}],
            started_at="2024-01-01T10:00:00",
            updated_at="2024-01-01T11:00:00",
        )

        result = status.to_dict()

        assert result == {
            "brief_id": 42,
            "status": "processing",
            "progress": 75.5,
            "current_task": "content_analysis",
            "tasks": {"serp_search": {"completed": True}},
            "errors": [{"task": "task1", "error": "failed"}],
            "started_at": "2024-01-01T10:00:00",
            "updated_at": "2024-01-01T11:00:00",
        }

    @pytest.mark.parametrize(
        "input_progress,expected_progress",
        [
            (33.333333, 33.33),
            (66.666666, 66.67),
            (50.005, 50.01),
            (99.999, 100.0),
            (0.001, 0.0),
            (100.0, 100.0),
            (0.0, 0.0),
        ],
    )
    def test_to_dict_rounds_progress_to_two_decimals(
        self, input_progress: float, expected_progress: float
    ) -> None:
        """Progress value is rounded to 2 decimal places."""
        status = ProcessingStatus(brief_id=1, status="processing", progress=input_progress)

        result = status.to_dict()

        assert result["progress"] == expected_progress

    def test_to_dict_preserves_task_structure(self) -> None:
        """Complex nested task structure is preserved exactly."""
        tasks = {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
                "status": "completed",
            },
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
                "completed_at": None,
                "status": "in_progress",
            },
        }
        status = ProcessingStatus(brief_id=1, status="processing", tasks=tasks)

        result = status.to_dict()

        assert result["tasks"] == {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
                "status": "completed",
            },
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
                "completed_at": None,
                "status": "in_progress",
            },
        }

    def test_to_dict_preserves_error_structure(self) -> None:
        """List of error dicts is preserved exactly."""
        errors = [
            {
                "task": "serp_search",
                "error": "API rate limit exceeded",
                "timestamp": "2024-01-01T10:00:00",
            },
            {
                "task": "content_analysis",
                "error": "Connection timeout",
                "timestamp": "2024-01-01T10:05:00",
            },
        ]
        status = ProcessingStatus(brief_id=1, status="failed", errors=errors)

        result = status.to_dict()

        assert result["errors"] == [
            {
                "task": "serp_search",
                "error": "API rate limit exceeded",
                "timestamp": "2024-01-01T10:00:00",
            },
            {
                "task": "content_analysis",
                "error": "Connection timeout",
                "timestamp": "2024-01-01T10:05:00",
            },
        ]


class TestProcessingStatusToResponse:
    """Tests for ProcessingStatus.to_response method."""

    def test_to_response_returns_processing_status_response_instance(self) -> None:
        """Returns ProcessingStatusResponse instance."""
        status = ProcessingStatus(brief_id=42, status="processing")

        result = status.to_response()

        assert isinstance(result, ProcessingStatusResponse)

    def test_to_response_maps_all_fields_correctly(self) -> None:
        """All fields are mapped correctly to response model."""
        status = ProcessingStatus(
            brief_id=42,
            status="completed",
            progress=100.0,
            current_task="",
            tasks={"serp_search": {"completed": True, "status": "completed"}},
            errors=[],
            started_at="2024-01-01T10:00:00",
            updated_at="2024-01-01T11:00:00",
        )

        result = status.to_response()

        assert result.brief_id == 42
        assert result.status == "completed"
        assert result.progress == 100.0
        assert result.current_task == ""
        # Pydantic parses string dates to datetime objects
        assert result.started_at == datetime(2024, 1, 1, 10, 0, 0)
        assert result.updated_at == datetime(2024, 1, 1, 11, 0, 0)

    def test_to_response_converts_tasks_to_task_status_models(self) -> None:
        """Tasks dict values are converted to TaskStatus model instances."""
        tasks = {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
                "status": "completed",
            },
        }
        status = ProcessingStatus(brief_id=1, status="processing", tasks=tasks)

        result = status.to_response()

        # Pydantic converts task dicts to TaskStatus model instances
        assert "serp_search" in result.tasks
        task_status = result.tasks["serp_search"]
        assert task_status.completed is True
        assert task_status.started_at == datetime(2024, 1, 1, 10, 0, 0)
        assert task_status.completed_at == datetime(2024, 1, 1, 10, 5, 0)
        assert task_status.status == "completed"


class TestProcessingStatusServiceInit:
    """Tests for ProcessingStatusService.__init__."""

    def test_init_stores_redis_client(self, arq_redis: ArqRedis) -> None:
        """Redis client is stored as instance attribute."""
        service = ProcessingStatusService(redis=arq_redis)

        assert service.redis is arq_redis


class TestProcessingStatusServiceDecode:
    """Tests for ProcessingStatusService._decode method."""

    def test_decode_returns_none_for_none_input(self, arq_redis: ArqRedis) -> None:
        """Returns None when input is None."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._decode(None)

        assert result is None

    def test_decode_returns_string_unchanged(self, arq_redis: ArqRedis) -> None:
        """Returns string input unchanged."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._decode("test_string")

        assert result == "test_string"

    def test_decode_converts_bytes_to_string(self, arq_redis: ArqRedis) -> None:
        """Converts bytes to UTF-8 string."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._decode(b"bytes_value")

        assert result == "bytes_value"


class TestProcessingStatusServiceDecodeDict:
    """Tests for ProcessingStatusService._decode_dict method."""

    def test_decode_dict_converts_bytes_keys_and_values(self, arq_redis: ArqRedis) -> None:
        """Converts all bytes keys and values to strings."""
        service = ProcessingStatusService(redis=arq_redis)
        input_dict: dict[bytes | str, bytes | str] = {
            b"key1": b"value1",
            b"key2": b"value2",
        }

        result = service._decode_dict(input_dict)

        assert result == {"key1": "value1", "key2": "value2"}

    def test_decode_dict_returns_empty_dict_for_empty_input(self, arq_redis: ArqRedis) -> None:
        """Returns empty dict when input is empty."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._decode_dict({})

        assert result == {}

    def test_decode_dict_preserves_string_keys_and_values(self, arq_redis: ArqRedis) -> None:
        """String keys and values are preserved unchanged."""
        service = ProcessingStatusService(redis=arq_redis)
        input_dict: dict[bytes | str, bytes | str] = {
            "key1": "value1",
            "key2": "value2",
        }

        result = service._decode_dict(input_dict)

        assert result == {"key1": "value1", "key2": "value2"}

    def test_decode_dict_handles_mixed_types(self, arq_redis: ArqRedis) -> None:
        """Handles mix of bytes and string keys/values."""
        service = ProcessingStatusService(redis=arq_redis)
        input_dict: dict[bytes | str, bytes | str] = {
            b"bytes_key": "string_value",
            "string_key": b"bytes_value",
        }

        result = service._decode_dict(input_dict)

        assert result == {"bytes_key": "string_value", "string_key": "bytes_value"}


class TestProcessingStatusServiceParseJsonSafe:
    """Tests for ProcessingStatusService._parse_json_safe method."""

    def test_parse_json_safe_returns_parsed_dict(self, arq_redis: ArqRedis) -> None:
        """Parses valid JSON dict string."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._parse_json_safe('{"key": "value", "num": 42}', {})

        assert result == {"key": "value", "num": 42}

    def test_parse_json_safe_returns_parsed_list(self, arq_redis: ArqRedis) -> None:
        """Parses valid JSON list string."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._parse_json_safe('["a", "b", "c"]', [])

        assert result == ["a", "b", "c"]

    def test_parse_json_safe_returns_default_for_none(self, arq_redis: ArqRedis) -> None:
        """Returns default when input is None."""
        service = ProcessingStatusService(redis=arq_redis)
        default = {"default": True}

        result = service._parse_json_safe(None, default)

        assert result == {"default": True}

    def test_parse_json_safe_returns_default_for_empty_string(self, arq_redis: ArqRedis) -> None:
        """Returns default when input is empty string."""
        service = ProcessingStatusService(redis=arq_redis)
        default: list[Any] = []

        result = service._parse_json_safe("", default)

        assert result == []

    def test_parse_json_safe_returns_default_for_invalid_json(self, arq_redis: ArqRedis) -> None:
        """Returns default when JSON parsing fails."""
        service = ProcessingStatusService(redis=arq_redis)
        default = {"fallback": "value"}

        result = service._parse_json_safe("{invalid json}", default)

        assert result == {"fallback": "value"}


class TestProcessingStatusServiceFormatTaskData:
    """Tests for ProcessingStatusService._format_task_data method."""

    def test_format_task_data_empty_dict_returns_empty_dict(self, arq_redis: ArqRedis) -> None:
        """Returns empty dict when input is empty."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._format_task_data({})

        assert result == {}

    def test_format_task_data_sets_status_completed_when_completed_true(
        self, arq_redis: ArqRedis
    ) -> None:
        """Sets status to 'completed' when completed is True."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {"serp_search": {"completed": True}}

        result = service._format_task_data(tasks)

        assert result == {
            "serp_search": {
                "completed": True,
                "started_at": None,
                "completed_at": None,
                "status": "completed",
            }
        }

    def test_format_task_data_sets_status_in_progress_when_completed_false(
        self, arq_redis: ArqRedis
    ) -> None:
        """Sets status to 'in_progress' when completed is False."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {"content_analysis": {"completed": False}}

        result = service._format_task_data(tasks)

        assert result == {
            "content_analysis": {
                "completed": False,
                "started_at": None,
                "completed_at": None,
                "status": "in_progress",
            }
        }

    def test_format_task_data_preserves_timestamps(self, arq_redis: ArqRedis) -> None:
        """Preserves started_at and completed_at timestamps."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
            }
        }

        result = service._format_task_data(tasks)

        assert result == {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
                "status": "completed",
            }
        }

    def test_format_task_data_handles_multiple_tasks(self, arq_redis: ArqRedis) -> None:
        """Formats multiple tasks correctly."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks: dict[str, dict[str, Any]] = {
            "serp_search": {"completed": True, "started_at": "2024-01-01T10:00:00"},
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
            },
            "keyword_extraction": {"completed": True},
        }

        result = service._format_task_data(tasks)

        assert result == {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": None,
                "status": "completed",
            },
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
                "completed_at": None,
                "status": "in_progress",
            },
            "keyword_extraction": {
                "completed": True,
                "started_at": None,
                "completed_at": None,
                "status": "completed",
            },
        }


class TestProcessingStatusServiceCalculateProgress:
    """Tests for ProcessingStatusService._calculate_progress method."""

    def test_calculate_progress_returns_zero_for_empty_tasks(self, arq_redis: ArqRedis) -> None:
        """Returns 0 when tasks dict is empty."""
        service = ProcessingStatusService(redis=arq_redis)

        result = service._calculate_progress({})

        assert result == 0

    def test_calculate_progress_returns_zero_when_no_tasks_completed(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns 0 when no tasks are completed."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {
            "task1": {"completed": False},
            "task2": {"completed": False},
            "task3": {"completed": False},
        }

        result = service._calculate_progress(tasks)

        assert result == 0

    def test_calculate_progress_returns_100_when_all_completed(self, arq_redis: ArqRedis) -> None:
        """Returns 100 when all tasks are completed."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {
            "task1": {"completed": True},
            "task2": {"completed": True},
            "task3": {"completed": True},
        }

        result = service._calculate_progress(tasks)

        assert result == 100.0

    @pytest.mark.parametrize(
        "completed_count,total_count,expected",
        [
            (1, 2, 50.0),
            (1, 3, pytest.approx(33.333333, rel=1e-5)),
            (2, 3, pytest.approx(66.666666, rel=1e-5)),
            (1, 4, 25.0),
            (3, 4, 75.0),
            (1, 5, 20.0),
            (4, 5, 80.0),
        ],
    )
    def test_calculate_progress_returns_correct_percentage(
        self, arq_redis: ArqRedis, completed_count: int, total_count: int, expected: float
    ) -> None:
        """Returns correct percentage based on completed/total ratio."""
        service = ProcessingStatusService(redis=arq_redis)
        tasks = {}
        for i in range(total_count):
            tasks[f"task{i}"] = {"completed": i < completed_count}

        result = service._calculate_progress(tasks)

        assert result == expected


class TestProcessingStatusServiceGetFromGraphKey:
    """Tests for ProcessingStatusService.get_from_graph_key method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_returns_none_when_key_not_exists(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when graph key doesn't exist in Redis."""
        service = ProcessingStatusService(redis=arq_redis)

        result = await service.get_from_graph_key(document_id=999)

        assert result is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_returns_status_from_redis_data(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns ProcessingStatus populated from Redis hash data."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "current_task": "content_analysis",
                    "progress": "75.5",
                    "tasks": "{}",
                    "errors": "[]",
                    "started_at": "2024-01-01T10:00:00",
                    "updated_at": "2024-01-01T11:00:00",
                },
            ),
        )

        result = await service.get_from_graph_key(document_id=42)

        assert result is not None
        assert result.brief_id == 42
        assert result.status == "processing"
        assert result.progress == 75.5
        assert result.current_task == "content_analysis"
        assert result.started_at == "2024-01-01T10:00:00"
        assert result.updated_at == "2024-01-01T11:00:00"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_parses_tasks_json(self, arq_redis: ArqRedis) -> None:
        """Parses tasks JSON and formats task data."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        tasks_json = json.dumps(
            {
                "serp_search": {"completed": True, "started_at": "2024-01-01T10:00:00"},
                "content_analysis": {"completed": False},
            }
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "tasks": tasks_json,
                    "errors": "[]",
                },
            ),
        )

        result = await service.get_from_graph_key(document_id=42)

        assert result is not None
        assert result.tasks == {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": None,
                "status": "completed",
            },
            "content_analysis": {
                "completed": False,
                "started_at": None,
                "completed_at": None,
                "status": "in_progress",
            },
        }

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_parses_errors_json(self, arq_redis: ArqRedis) -> None:
        """Parses errors JSON into list."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        errors_json = json.dumps(
            [
                {"task": "serp_search", "error": "Rate limited"},
                {"task": "content_analysis", "error": "Timeout"},
            ]
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "tasks": "{}",
                    "errors": errors_json,
                },
            ),
        )

        result = await service.get_from_graph_key(document_id=42)

        assert result is not None
        assert result.errors == [
            {"task": "serp_search", "error": "Rate limited"},
            {"task": "content_analysis", "error": "Timeout"},
        ]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_uses_stored_progress_when_available(
        self, arq_redis: ArqRedis
    ) -> None:
        """Uses stored progress value instead of calculating from tasks."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        # Tasks show 50% complete but stored progress is 75
        tasks_json = json.dumps(
            {
                "task1": {"completed": True},
                "task2": {"completed": False},
            }
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "tasks": tasks_json,
                    "errors": "[]",
                    "progress": "75.0",
                },
            ),
        )

        result = await service.get_from_graph_key(document_id=42)

        assert result is not None
        assert result.progress == 75.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_calculates_progress_when_not_stored(
        self, arq_redis: ArqRedis
    ) -> None:
        """Calculates progress from tasks when not stored."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        # 2 of 4 tasks completed = 50%
        tasks_json = json.dumps(
            {
                "task1": {"completed": True},
                "task2": {"completed": True},
                "task3": {"completed": False},
                "task4": {"completed": False},
            }
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "tasks": tasks_json,
                    "errors": "[]",
                },
            ),
        )

        result = await service.get_from_graph_key(document_id=42)

        assert result is not None
        assert result.progress == 50.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_graph_key_returns_none_on_parse_error(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when Redis operation raises exception."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        # Create key so exists check passes
        await cast(
            Awaitable[int],
            arq_redis.hset(graph_key, mapping={"current_task": "task1"}),
        )

        with patch.object(service.redis, "hgetall", side_effect=Exception("Redis error")):
            result = await service.get_from_graph_key(document_id=42)

        assert result is None


class TestProcessingStatusServiceGetFromTaskGraph:
    """Tests for ProcessingStatusService.get_from_task_graph method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_returns_none_when_key_not_exists(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when task graph key doesn't exist."""
        service = ProcessingStatusService(redis=arq_redis)

        result = await service.get_from_task_graph(document_id=999)

        assert result is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_returns_status_from_graph_metadata(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns ProcessingStatus from task graph metadata."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "running",
                    "task_count": "4",
                    "start_time": "2024-01-01T10:00:00",
                    "end_time": "2024-01-01T11:00:00",
                },
            ),
        )

        result = await service.get_from_task_graph(document_id=42)

        assert result is not None
        assert result.brief_id == 42
        assert result.status == "running"
        assert result.started_at == "2024-01-01T10:00:00"
        assert result.updated_at == "2024-01-01T11:00:00"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_collects_individual_task_statuses(
        self, arq_redis: ArqRedis
    ) -> None:
        """Collects task statuses from individual task keys."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "running",
                    "task_count": "2",
                },
            ),
        )

        # Individual task keys
        await cast(
            Awaitable[int],
            arq_redis.hset(
                "task:brief_42:serp_search",
                mapping={
                    "status": "completed",
                    "start_time": "2024-01-01T10:00:00",
                    "end_time": "2024-01-01T10:05:00",
                },
            ),
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                "task:brief_42:content_analysis",
                mapping={
                    "status": "pending",
                },
            ),
        )

        result = await service.get_from_task_graph(document_id=42)

        assert result is not None
        assert "serp_search" in result.tasks
        assert result.tasks["serp_search"] == {
            "completed": True,
            "started_at": "2024-01-01T10:00:00",
            "completed_at": "2024-01-01T10:05:00",
            "status": "completed",
        }
        assert "content_analysis" in result.tasks
        assert result.tasks["content_analysis"] == {
            "completed": False,
            "started_at": None,
            "completed_at": None,
            "status": "pending",
        }

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_identifies_current_running_task(
        self, arq_redis: ArqRedis
    ) -> None:
        """Sets current_task to the task with 'running' status."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "running",
                    "task_count": "2",
                },
            ),
        )

        await cast(
            Awaitable[int],
            arq_redis.hset(
                "task:brief_42:serp_search",
                mapping={"status": "completed"},
            ),
        )
        await cast(
            Awaitable[int],
            arq_redis.hset(
                "task:brief_42:content_analysis",
                mapping={"status": "running"},
            ),
        )

        result = await service.get_from_task_graph(document_id=42)

        assert result is not None
        assert result.current_task == "content_analysis"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_calculates_progress_from_completed_tasks(
        self, arq_redis: ArqRedis
    ) -> None:
        """Calculates progress based on completed tasks vs task_count."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "running",
                    "task_count": "4",
                },
            ),
        )

        # 2 completed, 2 not - should be 50%
        await cast(
            Awaitable[int],
            arq_redis.hset("task:brief_42:task1", mapping={"status": "completed"}),
        )
        await cast(
            Awaitable[int],
            arq_redis.hset("task:brief_42:task2", mapping={"status": "completed"}),
        )
        await cast(
            Awaitable[int],
            arq_redis.hset("task:brief_42:task3", mapping={"status": "running"}),
        )
        await cast(
            Awaitable[int],
            arq_redis.hset("task:brief_42:task4", mapping={"status": "pending"}),
        )

        result = await service.get_from_task_graph(document_id=42)

        assert result is not None
        assert result.progress == 50.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_includes_error_when_present(
        self, arq_redis: ArqRedis
    ) -> None:
        """Includes error in errors list when error field is set."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "failed",
                    "task_count": "2",
                    "error": "Pipeline failed: Connection timeout",
                    "start_time": "2024-01-01T10:00:00",
                    "end_time": "2024-01-01T10:05:00",
                },
            ),
        )

        result = await service.get_from_task_graph(document_id=42)

        assert result is not None
        assert result.errors == [
            {
                "task": "overall_processing",
                "error": "Pipeline failed: Connection timeout",
                "timestamp": "2024-01-01T10:05:00",
            }
        ]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_from_task_graph_returns_none_on_error(self, arq_redis: ArqRedis) -> None:
        """Returns None when Redis operation raises exception."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        # Create key so exists check passes
        await cast(
            Awaitable[int],
            arq_redis.hset(task_graph_key, "dummy", "value"),
        )

        with patch.object(service.redis, "pipeline", side_effect=Exception("Redis error")):
            result = await service.get_from_task_graph(document_id=42)

        assert result is None


class TestProcessingStatusServiceFromDocumentMetadata:
    """Tests for ProcessingStatusService.from_document_metadata static method."""

    def test_from_document_metadata_returns_none_when_no_analysis_metadata_attribute(
        self,
    ) -> None:
        """Returns None when document lacks analysis_metadata attribute."""
        mock_document = object()

        result = ProcessingStatusService.from_document_metadata(mock_document)  # type: ignore[arg-type]

        assert result is None

    def test_from_document_metadata_returns_none_when_analysis_metadata_is_none(self) -> None:
        """Returns None when document.analysis_metadata is None."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = None

        result = ProcessingStatusService.from_document_metadata(mock_document)

        assert result is None

    def test_from_document_metadata_returns_none_when_no_processing_progress(self) -> None:
        """Returns None when analysis_metadata has no processing_progress key."""
        mock_document = MagicMock()
        mock_document.analysis_metadata = {"other_key": "value"}

        result = ProcessingStatusService.from_document_metadata(mock_document)

        assert result is None

    def test_from_document_metadata_returns_status_from_progress_data(self) -> None:
        """Returns ProcessingStatus populated from processing_progress data."""
        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "processing"
        mock_document.analysis_metadata = {
            "processing_progress": {
                "status": "completed",
                "progress": 100.0,
                "current_task": "",
                "started_at": "2024-01-01T10:00:00",
                "updated_at": "2024-01-01T11:00:00",
            }
        }

        result = ProcessingStatusService.from_document_metadata(mock_document)

        assert result is not None
        assert result.brief_id == 42
        assert result.status == "completed"
        assert result.progress == 100.0
        assert result.current_task == ""
        assert result.started_at == "2024-01-01T10:00:00"
        assert result.updated_at == "2024-01-01T11:00:00"

    def test_from_document_metadata_uses_document_status_as_fallback(self) -> None:
        """Uses document.status when processing_progress.status is missing."""
        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "draft"
        mock_document.analysis_metadata = {
            "processing_progress": {
                "progress": 0,
            }
        }

        result = ProcessingStatusService.from_document_metadata(mock_document)

        assert result is not None
        assert result.status == "draft"


class TestProcessingStatusServiceGetStatus:
    """Tests for ProcessingStatusService.get_status method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_status_returns_graph_key_data_when_available(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns status from graph key when it exists."""
        service = ProcessingStatusService(redis=arq_redis)
        graph_key = "brief:42:task_chain"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                graph_key,
                mapping={
                    "current_task": "content_analysis",
                    "progress": "75.0",
                    "tasks": "{}",
                    "errors": "[]",
                },
            ),
        )

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "draft"

        result = await service.get_status(document_id=42, document=mock_document)

        assert result.brief_id == 42
        assert result.status == "processing"
        assert result.progress == 75.0
        assert result.current_task == "content_analysis"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_status_falls_back_to_task_graph_when_graph_key_missing(
        self, arq_redis: ArqRedis
    ) -> None:
        """Falls back to task graph when graph key doesn't exist."""
        service = ProcessingStatusService(redis=arq_redis)
        task_graph_key = "task_graph:brief_42"

        await cast(
            Awaitable[int],
            arq_redis.hset(
                task_graph_key,
                mapping={
                    "status": "running",
                    "task_count": "2",
                },
            ),
        )

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "draft"

        result = await service.get_status(document_id=42, document=mock_document)

        assert result.brief_id == 42
        assert result.status == "running"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_status_falls_back_to_document_metadata_when_redis_empty(
        self, arq_redis: ArqRedis
    ) -> None:
        """Falls back to document metadata when Redis has no data."""
        service = ProcessingStatusService(redis=arq_redis)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "completed"
        mock_document.analysis_metadata = {
            "processing_progress": {
                "status": "completed",
                "progress": 100.0,
                "current_task": "",
            }
        }

        result = await service.get_status(document_id=42, document=mock_document)

        assert result.brief_id == 42
        assert result.status == "completed"
        assert result.progress == 100.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_status_returns_default_status_when_all_sources_empty(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns default ProcessingStatus when all sources have no data."""
        service = ProcessingStatusService(redis=arq_redis)

        mock_document = MagicMock()
        mock_document.id = 42
        mock_document.status = "draft"
        mock_document.analysis_metadata = None

        result = await service.get_status(document_id=42, document=mock_document)

        assert result.brief_id == 42
        assert result.status == "draft"
        assert result.progress == 0
        assert result.current_task == ""
        assert result.tasks == {}
        assert result.errors == []
