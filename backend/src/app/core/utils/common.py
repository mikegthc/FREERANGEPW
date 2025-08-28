from collections.abc import Hashable, Mapping, Sequence
from typing import Any, TypeVar, cast, overload

import lexorank

T = TypeVar("T")
K = TypeVar("K", bound=Hashable)


@overload
def get_nested(
    data: Mapping[K, Any], keys: Sequence[K], default: None = ..., none_is_missing: bool = ...
) -> Any | None: ...
@overload
def get_nested(data: Mapping[K, Any], keys: Sequence[K], default: T, none_is_missing: bool = ...) -> T: ...
def get_nested(
    data: Mapping[K, Any], keys: Sequence[K], default: T | None = None, none_is_missing: bool = True
) -> T | None:
    """Safely retrieve a value from a nested mapping using a sequence of keys.

    If a key is missing or (optionally) if a value is None, return the default.

    Parameters:
        data: The top-level mapping to traverse.
        keys: A sequence of keys to follow through nested mappings.
        default: The value to return if any key is missing or value is None.
        none_is_missing: If True, treats None as equivalent to a missing key.

    Returns:
        The found value or the default.
    """
    current: Any = data
    for key in keys:
        if isinstance(current, Mapping) and key in current:
            current = current[key]
            if none_is_missing and current is None:
                return default
        else:
            return default
    return cast(T | None, current)


def get_lexorank(prev_rank: str | None = None, next_rank: str | None = None) -> str:
    """Get a lexorank between two existing ranks."""
    if prev_rank is None and next_rank is None:
        return str(lexorank.middle(lexorank.Bucket.BUCEKT_0).next())
    if prev_rank is None and next_rank:
        return str(lexorank.parse(next_rank).prev())
    if next_rank is None and prev_rank:
        return str(lexorank.parse(prev_rank).next())
    prev_obj = lexorank.parse(prev_rank)  # type: ignore[arg-type]
    next_obj = lexorank.parse(next_rank)  # type: ignore[arg-type]
    if prev_obj >= next_obj:
        raise ValueError("prev_rank must be less than next_rank.")
    return str(lexorank.between(prev_obj, next_obj))
