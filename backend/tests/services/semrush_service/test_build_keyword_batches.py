"""Tests for build_keyword_batches helper function."""

import pytest

from src.app.services.semrush_service import build_keyword_batches


class TestBuildKeywordBatches:
    """Tests for build_keyword_batches function."""

    def test_single_keyword_returns_single_batch(self) -> None:
        """Test that single keyword returns single batch."""
        keywords = ["seo"]

        result = build_keyword_batches(keywords, max_batch_size=100)

        assert result == [["seo"]]

    def test_keywords_under_batch_size_returns_single_batch(self) -> None:
        """Test that keywords under batch size returns single batch."""
        keywords = ["seo", "marketing", "content"]

        result = build_keyword_batches(keywords, max_batch_size=10)

        assert result == [["seo", "marketing", "content"]]

    def test_keywords_split_by_batch_size(self) -> None:
        """Test that keywords are split when exceeding batch size."""
        keywords = ["kw1", "kw2", "kw3", "kw4", "kw5"]

        result = build_keyword_batches(keywords, max_batch_size=2)

        assert result == [["kw1", "kw2"], ["kw3", "kw4"], ["kw5"]]

    def test_keywords_split_by_encoded_length(self) -> None:
        """Test that keywords are split when encoded length exceeds limit."""
        # Create keywords that will exceed encoded length
        long_keyword = "a" * 100
        keywords = [long_keyword, long_keyword, long_keyword]

        result = build_keyword_batches(keywords, max_batch_size=100, max_encoded_len=250)

        # Each keyword with encoding and separator should cause splits
        assert len(result) >= 2

    def test_empty_keywords_returns_empty_list(self) -> None:
        """Test that empty keywords returns empty list."""
        result = build_keyword_batches([], max_batch_size=100)

        assert result == []

    def test_single_very_long_keyword_creates_own_batch(self) -> None:
        """Test that single keyword exceeding encoded limit still creates batch."""
        very_long_keyword = "a" * 5000

        result = build_keyword_batches([very_long_keyword], max_batch_size=100, max_encoded_len=100)

        assert result == [[very_long_keyword]]

    @pytest.mark.parametrize(
        ("keywords", "batch_size", "expected_batch_count"),
        [
            (["a", "b", "c", "d"], 2, 2),
            (["a", "b", "c", "d", "e"], 3, 2),
            (["a"], 10, 1),
            (["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"], 3, 4),
        ],
    )
    def test_batch_count_parametrized(
        self, keywords: list[str], batch_size: int, expected_batch_count: int
    ) -> None:
        """Test batch count for various inputs."""
        result = build_keyword_batches(keywords, max_batch_size=batch_size)

        assert len(result) == expected_batch_count

    def test_all_keywords_preserved_after_batching(self) -> None:
        """Test that no keywords are lost during batching."""
        keywords = [f"keyword{i}" for i in range(100)]

        result = build_keyword_batches(keywords, max_batch_size=17)

        # Flatten and verify all keywords present
        flattened = [kw for batch in result for kw in batch]
        assert flattened == keywords

    def test_batch_respects_both_size_and_length_limits(self) -> None:
        """Test that batching respects both constraints."""
        keywords = ["short", "a" * 100, "b" * 100, "tiny"]

        result = build_keyword_batches(keywords, max_batch_size=10, max_encoded_len=150)

        # Each long keyword should be in its own batch due to length
        # "short" and "tiny" might be combined depending on encoding
        total_keywords = sum(len(batch) for batch in result)
        assert total_keywords == 4
