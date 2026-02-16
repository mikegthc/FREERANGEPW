"""Tests for common utility functions.

Tests cover:
- get_nested: Safe nested dictionary access
- get_lexorank: Single lexorank generation between bounds
- get_n_lexorank: Multiple lexorank generation with even distribution
"""

from typing import Any

import pytest

from src.app.core.utils.common import get_lexorank, get_n_lexorank, get_nested


@pytest.mark.unit
class TestGetNested:
    """Tests for get_nested() function."""

    @pytest.mark.parametrize(
        ("data", "keys", "expected"),
        [
            ({"a": 1}, ["a"], 1),
            ({"a": "value"}, ["a"], "value"),
            ({"a": [1, 2, 3]}, ["a"], [1, 2, 3]),
            ({"a": {"nested": True}}, ["a"], {"nested": True}),
        ],
        ids=["int_value", "string_value", "list_value", "dict_value"],
    )
    def test_get_nested_single_key_success(
        self, data: dict[str, Any], keys: list[str], expected: Any
    ) -> None:
        """Test retrieving values with a single key."""
        result = get_nested(data, keys)
        assert result == expected

    @pytest.mark.parametrize(
        ("data", "keys", "expected"),
        [
            ({"a": {"b": 2}}, ["a", "b"], 2),
            ({"a": {"b": {"c": 3}}}, ["a", "b", "c"], 3),
            ({"x": {"y": {"z": {"deep": "value"}}}}, ["x", "y", "z", "deep"], "value"),
        ],
        ids=["two_levels", "three_levels", "four_levels"],
    )
    def test_get_nested_multiple_keys_success(
        self, data: dict[str, Any], keys: list[str], expected: Any
    ) -> None:
        """Test retrieving values from nested structures."""
        result = get_nested(data, keys)
        assert result == expected

    @pytest.mark.parametrize(
        ("data", "keys"),
        [
            ({"a": 1}, ["b"]),
            ({"a": 1}, ["a", "b"]),
            ({}, ["a"]),
        ],
        ids=["missing_top_level", "missing_nested", "empty_dict"],
    )
    def test_get_nested_missing_key_returns_none_default(
        self, data: dict[str, Any], keys: list[str]
    ) -> None:
        """Test that missing keys return None by default."""
        result = get_nested(data, keys)
        assert result is None

    @pytest.mark.parametrize(
        ("data", "keys", "default", "expected"),
        [
            ({"a": 1}, ["b"], "fallback", "fallback"),
            ({"a": {"b": 1}}, ["a", "c"], 0, 0),
            ({}, ["x"], [], []),
            ({"a": 1}, ["missing"], {"default": True}, {"default": True}),
        ],
        ids=["string_default", "int_default", "list_default", "dict_default"],
    )
    def test_get_nested_missing_key_returns_custom_default(
        self, data: dict[str, Any], keys: list[str], default: Any, expected: Any
    ) -> None:
        """Test that missing keys return provided default value."""
        result = get_nested(data, keys, default=default)
        assert result == expected

    def test_get_nested_none_value_with_none_is_missing_true(self) -> None:
        """Test that None values are treated as missing when none_is_missing=True."""
        data: dict[str, Any] = {"a": {"b": None}}
        result = get_nested(data, ["a", "b"], default="fallback", none_is_missing=True)
        assert result == "fallback"

    def test_get_nested_none_value_with_none_is_missing_false(self) -> None:
        """Test that None values are returned when none_is_missing=False."""
        data: dict[str, Any] = {"a": {"b": None}}
        result = get_nested(data, ["a", "b"], default="fallback", none_is_missing=False)
        assert result is None

    def test_get_nested_intermediate_none_with_none_is_missing_true(self) -> None:
        """Test that intermediate None values return default when none_is_missing=True."""
        data: dict[str, Any] = {"a": None}
        result = get_nested(data, ["a", "b"], default="fallback", none_is_missing=True)
        assert result == "fallback"

    def test_get_nested_empty_keys_returns_original_data(self) -> None:
        """Test that empty keys sequence returns the original data."""
        data: dict[str, int] = {"a": 1, "b": 2}
        result = get_nested(data, [])
        assert result == data

    def test_get_nested_non_mapping_intermediate_returns_default(self) -> None:
        """Test that non-mapping intermediate values return default."""
        data: dict[str, Any] = {"a": "not_a_dict"}
        result = get_nested(data, ["a", "b"], default="fallback")
        assert result == "fallback"

    def test_get_nested_non_mapping_intermediate_list_returns_default(self) -> None:
        """Test that list intermediate values return default."""
        data: dict[str, Any] = {"a": [1, 2, 3]}
        result = get_nested(data, ["a", "b"], default="fallback")
        assert result == "fallback"

    @pytest.mark.parametrize(
        ("data", "keys", "expected"),
        [
            ({1: "one"}, [1], "one"),
            ({(1, 2): "tuple_key"}, [(1, 2)], "tuple_key"),
            ({"a": {1: "nested_int_key"}}, ["a", 1], "nested_int_key"),
        ],
        ids=["int_key", "tuple_key", "mixed_keys"],
    )
    def test_get_nested_various_hashable_key_types(
        self, data: dict[Any, Any], keys: list[Any], expected: Any
    ) -> None:
        """Test that various hashable key types work correctly."""
        result = get_nested(data, keys)
        assert result == expected


@pytest.mark.unit
class TestGetLexorank:
    """Tests for get_lexorank() function."""

    def test_get_lexorank_no_bounds_returns_valid_rank(self) -> None:
        """Test that no bounds returns a valid lexorank string."""
        result = get_lexorank()
        assert isinstance(result, str)
        assert len(result) > 0
        assert "|" in result  # lexorank format includes bucket separator

    def test_get_lexorank_only_prev_returns_greater_rank(self) -> None:
        """Test that rank after prev_rank is greater."""
        prev_rank = get_lexorank()
        result = get_lexorank(prev_rank=prev_rank)
        assert result > prev_rank

    def test_get_lexorank_only_next_returns_lesser_rank(self) -> None:
        """Test that rank before next_rank is lesser."""
        next_rank = get_lexorank()
        result = get_lexorank(next_rank=next_rank)
        assert result < next_rank

    def test_get_lexorank_both_bounds_returns_middle_rank(self) -> None:
        """Test that rank between bounds is properly ordered."""
        prev_rank = get_lexorank()
        next_rank = get_lexorank(prev_rank=prev_rank)

        result = get_lexorank(prev_rank=prev_rank, next_rank=next_rank)

        assert prev_rank < result < next_rank

    def test_get_lexorank_invalid_order_raises_value_error(self) -> None:
        """Test that prev_rank >= next_rank raises ValueError."""
        rank1 = get_lexorank()
        rank2 = get_lexorank(prev_rank=rank1)  # rank2 > rank1

        with pytest.raises(ValueError, match="prev_rank must be less than next_rank"):
            get_lexorank(prev_rank=rank2, next_rank=rank1)

    def test_get_lexorank_equal_ranks_raises_value_error(self) -> None:
        """Test that equal ranks raise ValueError."""
        rank = get_lexorank()

        with pytest.raises(ValueError, match="prev_rank must be less than next_rank"):
            get_lexorank(prev_rank=rank, next_rank=rank)

    @pytest.mark.parametrize("iterations", [5, 10, 20])
    def test_get_lexorank_multiple_insertions_maintain_order(
        self, iterations: int
    ) -> None:
        """Test that multiple sequential insertions maintain proper ordering."""
        ranks: list[str] = []
        prev = None

        for _ in range(iterations):
            rank = get_lexorank(prev_rank=prev)
            ranks.append(rank)
            prev = rank

        assert ranks == sorted(ranks)


@pytest.mark.unit
class TestGetNLexorank:
    """Tests for get_n_lexorank() function."""

    @pytest.mark.parametrize("n", [0, -1, -10])
    def test_get_n_lexorank_non_positive_returns_empty(self, n: int) -> None:
        """Test that n <= 0 returns empty list."""
        result = get_n_lexorank(n=n)
        assert result == []

    @pytest.mark.parametrize("n", [1, 3, 5, 10])
    def test_get_n_lexorank_no_bounds_returns_n_ranks(self, n: int) -> None:
        """Test that no bounds returns exactly n ranks."""
        result = get_n_lexorank(n=n)
        assert len(result) == n

    @pytest.mark.parametrize("n", [1, 3, 5])
    def test_get_n_lexorank_no_bounds_returns_sorted(self, n: int) -> None:
        """Test that ranks with no bounds are returned sorted."""
        result = get_n_lexorank(n=n)
        assert result == sorted(result)

    @pytest.mark.parametrize("n", [1, 3, 5])
    def test_get_n_lexorank_only_prev_returns_greater_ranks(self, n: int) -> None:
        """Test that all ranks are greater than prev_rank."""
        prev_rank = get_lexorank()
        result = get_n_lexorank(prev_rank=prev_rank, n=n)

        assert len(result) == n
        assert all(rank > prev_rank for rank in result)

    @pytest.mark.parametrize("n", [1, 3, 5])
    def test_get_n_lexorank_only_next_returns_lesser_ranks(self, n: int) -> None:
        """Test that all ranks are less than next_rank."""
        next_rank = get_lexorank()
        result = get_n_lexorank(next_rank=next_rank, n=n)

        assert len(result) == n
        assert all(rank < next_rank for rank in result)

    @pytest.mark.parametrize("n", [1, 3, 5, 10])
    def test_get_n_lexorank_both_bounds_returns_middle_ranks(self, n: int) -> None:
        """Test that all ranks are between bounds."""
        prev_rank = get_lexorank()
        # Create enough space between ranks
        next_rank = prev_rank
        for _ in range(20):
            next_rank = get_lexorank(prev_rank=next_rank)

        result = get_n_lexorank(prev_rank=prev_rank, next_rank=next_rank, n=n)

        assert len(result) == n
        assert all(prev_rank < rank < next_rank for rank in result)

    @pytest.mark.parametrize("n", [1, 3, 5, 10])
    def test_get_n_lexorank_returns_sorted_ascending(self, n: int) -> None:
        """Test that results are always sorted in ascending order."""
        prev_rank = get_lexorank()
        next_rank = prev_rank
        for _ in range(20):
            next_rank = get_lexorank(prev_rank=next_rank)

        result = get_n_lexorank(prev_rank=prev_rank, next_rank=next_rank, n=n)
        assert result == sorted(result)

    def test_get_n_lexorank_returns_unique_ranks(self) -> None:
        """Test that all returned ranks are unique."""
        result = get_n_lexorank(n=10)
        assert len(result) == len(set(result))

    def test_get_n_lexorank_invalid_order_raises_value_error(self) -> None:
        """Test that prev_rank >= next_rank raises ValueError."""
        rank1 = get_lexorank()
        rank2 = get_lexorank(prev_rank=rank1)  # rank2 > rank1

        with pytest.raises(ValueError, match="prev_rank must be less than next_rank"):
            get_n_lexorank(prev_rank=rank2, next_rank=rank1, n=5)

    def test_get_n_lexorank_single_rank_no_bounds(self) -> None:
        """Test getting a single rank with no bounds."""
        result = get_n_lexorank(n=1)
        assert len(result) == 1
        assert isinstance(result[0], str)

    def test_get_n_lexorank_single_rank_both_bounds(self) -> None:
        """Test getting a single rank between bounds."""
        prev_rank = get_lexorank()
        next_rank = get_lexorank(prev_rank=prev_rank)

        result = get_n_lexorank(prev_rank=prev_rank, next_rank=next_rank, n=1)

        assert len(result) == 1
        assert prev_rank < result[0] < next_rank

    def test_get_n_lexorank_distribution_is_relatively_even(self) -> None:
        """Test that ranks are distributed relatively evenly (not clustered)."""
        prev_rank = get_lexorank()
        next_rank = prev_rank
        for _ in range(50):
            next_rank = get_lexorank(prev_rank=next_rank)

        result = get_n_lexorank(prev_rank=prev_rank, next_rank=next_rank, n=5)

        # All ranks should be strictly increasing
        for i in range(len(result) - 1):
            assert result[i] < result[i + 1]

        # First rank should be closer to prev than to next
        assert result[0] > prev_rank
        # Last rank should be closer to next than to prev
        assert result[-1] < next_rank
