"""Tests for KeywordPlacementAnalyzer.__init__ method."""

from unittest.mock import MagicMock, patch

import pytest

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.keyword_placement"


@pytest.mark.unit
class TestInitWithoutContext:
    """Tests for initialization without worker context."""

    def test_init_no_context_creates_new_ai_service(self) -> None:
        with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
            mock_ai_instance = MagicMock()
            mock_ai_cls.return_value = mock_ai_instance

            analyzer = KeywordPlacementAnalyzer()

            mock_ai_cls.assert_called_once()
            assert analyzer.ai_service is mock_ai_instance

    def test_init_none_context_creates_new_ai_service(self) -> None:
        with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
            mock_ai_instance = MagicMock()
            mock_ai_cls.return_value = mock_ai_instance

            analyzer = KeywordPlacementAnalyzer(worker_ctx=None)

            mock_ai_cls.assert_called_once()
            assert analyzer.ai_service is mock_ai_instance


@pytest.mark.unit
class TestInitWithContext:
    """Tests for initialization with worker context."""

    def test_init_with_ai_service_in_context_reuses_it(self) -> None:
        mock_ai_service = MagicMock()
        ctx = {"ai_service": mock_ai_service}

        with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
            analyzer = KeywordPlacementAnalyzer(worker_ctx=ctx)

            mock_ai_cls.assert_not_called()
            assert analyzer.ai_service is mock_ai_service

    def test_init_with_context_without_ai_service_creates_new(self) -> None:
        ctx = {"other_key": "value"}

        with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
            mock_ai_instance = MagicMock()
            mock_ai_cls.return_value = mock_ai_instance

            analyzer = KeywordPlacementAnalyzer(worker_ctx=ctx)

            mock_ai_cls.assert_called_once()
            assert analyzer.ai_service is mock_ai_instance


@pytest.mark.unit
class TestInitCircuitBreaker:
    """Tests for circuit breaker initialization."""

    def test_init_creates_db_circuit_breaker_with_correct_params(self) -> None:
        with (
            patch(f"{MODULE_PATH}.AIService"),
            patch(f"{MODULE_PATH}.CircuitBreaker") as mock_cb_cls,
        ):
            KeywordPlacementAnalyzer()

            mock_cb_cls.assert_called_once_with(
                name="db-keyword-placement",
                failure_threshold=5,
                recovery_timeout=30,
                timeout=30,
            )
