"""Tests for ProcessingStatus.__init__ method."""

import pytest

from src.app.services.processing_status_service import ProcessingStatus


class TestProcessingStatusInit:
    """Tests for ProcessingStatus.__init__."""

    def test_init_required_params_sets_brief_id_and_status(self) -> None:
        """Required parameters brief_id and status are set correctly."""
        status = ProcessingStatus(brief_id=42, status="processing")

        assert status.brief_id == 42
        assert status.status == "processing"

    @pytest.mark.parametrize(
        "attr,expected",
        [
            ("progress", 0),
            ("current_task", ""),
            ("tasks", {}),
            ("errors", []),
            ("started_at", None),
            ("updated_at", None),
        ],
    )
    def test_init_default_values(self, attr: str, expected: object) -> None:
        """Default values are set when optional params not provided."""
        status = ProcessingStatus(brief_id=1, status="pending")

        assert getattr(status, attr) == expected

    def test_init_tasks_none_becomes_empty_dict(self) -> None:
        """Passing tasks=None results in empty dict."""
        status = ProcessingStatus(brief_id=1, status="pending", tasks=None)

        assert status.tasks == {}

    def test_init_errors_none_becomes_empty_list(self) -> None:
        """Passing errors=None results in empty list."""
        status = ProcessingStatus(brief_id=1, status="pending", errors=None)

        assert status.errors == []

    def test_init_with_all_params_sets_exact_values(self) -> None:
        """All provided parameters are assigned exactly."""
        tasks = {"task1": {"completed": True}}
        errors = [{"task": "task2", "error": "failed"}]

        status = ProcessingStatus(
            brief_id=123,
            status="completed",
            progress=75.5,
            current_task="analyzing",
            tasks=tasks,
            errors=errors,
            started_at="2024-01-01T10:00:00",
            updated_at="2024-01-01T11:00:00",
        )

        assert status.brief_id == 123
        assert status.status == "completed"
        assert status.progress == 75.5
        assert status.current_task == "analyzing"
        assert status.tasks == {"task1": {"completed": True}}
        assert status.errors == [{"task": "task2", "error": "failed"}]
        assert status.started_at == "2024-01-01T10:00:00"
        assert status.updated_at == "2024-01-01T11:00:00"

    def test_init_with_custom_tasks_preserves_structure(self) -> None:
        """Complex tasks dict is preserved exactly as provided."""
        tasks = {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
            },
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
                "completed_at": None,
            },
        }

        status = ProcessingStatus(brief_id=1, status="processing", tasks=tasks)

        assert status.tasks == {
            "serp_search": {
                "completed": True,
                "started_at": "2024-01-01T10:00:00",
                "completed_at": "2024-01-01T10:05:00",
            },
            "content_analysis": {
                "completed": False,
                "started_at": "2024-01-01T10:05:00",
                "completed_at": None,
            },
        }

    def test_init_with_custom_errors_preserves_structure(self) -> None:
        """List of error dicts is preserved exactly as provided."""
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

        assert status.errors == [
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
