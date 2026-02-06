"""Shared fixtures for keyword_placement tests."""

from unittest.mock import MagicMock, patch

import pytest

from src.app.core.worker.tasks.insights_tasks.keyword_placement import KeywordPlacementAnalyzer

MODULE_PATH = "src.app.core.worker.tasks.insights_tasks.keyword_placement"


@pytest.fixture
def analyzer() -> KeywordPlacementAnalyzer:
    """Create a KeywordPlacementAnalyzer with mocked AIService for pure-function testing."""
    with patch(f"{MODULE_PATH}.AIService") as mock_ai_cls:
        mock_ai_cls.return_value = MagicMock()
        instance = KeywordPlacementAnalyzer()
    return instance


@pytest.fixture
def sample_keywords() -> list[tuple[str, int]]:
    """Standard keyword tuples for testing."""
    return [
        ("versicherung vergleich", 101),
        ("kfz versicherung", 102),
        ("haftpflichtversicherung", 103),
    ]


@pytest.fixture
def sample_headings() -> list[tuple[str, int]]:
    """Standard heading tuples for testing."""
    return [
        ("h1:Versicherungen im Vergleich", 201),
        ("h2:Kfz-Versicherung Ratgeber", 202),
        ("h3:Haftpflicht FAQ", 203),
    ]
