from collections import deque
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


def get_n_lexorank(
    prev_rank: str | None = None,
    next_rank: str | None = None,
    n: int = 1,
) -> list[str]:
    """Generate ~evenly distributed lexoranks between prev_rank and next_rank.

    Strategy:
      - If both bounds exist: start with a single interval (prev, next).
        Repeatedly split intervals by inserting the midpoint rank (between).
        Use a FIFO queue (round-robin) so we don't keep splitting the same side.
        This yields a near-uniform spread across the whole range.
      - If only one bound exists: walk forward/backward with .next()/.prev().
      - If neither exists: start from middle and walk forward.

    Returns ranks in ascending order.
    """
    if n <= 0:
        return []

    # Neither bound -> start from middle and walk forward
    if prev_rank is None and next_rank is None:
        cur = lexorank.middle(lexorank.Bucket.BUCEKT_0)
        out = []
        for _ in range(n):
            cur = cur.next()
            out.append(str(cur))
        return out

    # Only next bound -> step backwards, then sort ascending
    if prev_rank is None and next_rank is not None:
        cur = lexorank.parse(next_rank)
        tmp = []
        for _ in range(n):
            cur = cur.prev()
            tmp.append(str(cur))
        tmp.sort()  # ensure ascending order
        return tmp

    # Only prev bound -> step forwards
    if next_rank is None and prev_rank is not None:
        cur = lexorank.parse(prev_rank)
        out = []
        for _ in range(n):
            cur = cur.next()
            out.append(str(cur))
        return out

    # Both bounds -> split intervals round-robin
    left = lexorank.parse(prev_rank)  # type: ignore[arg-type]
    right = lexorank.parse(next_rank)  # type: ignore[arg-type]

    if left >= right:
        raise ValueError("prev_rank must be less than next_rank.")

    # queue of open intervals we can split
    q = deque([(left, right)])
    ranks: list[str] = []

    while q and len(ranks) < n:
        a, b = q.popleft()
        mid = lexorank.between(a, b)
        ranks.append(str(mid))
        # push the two new sub-intervals back to the queue to be split later
        q.append((a, mid))
        q.append((mid, b))

    # Return sorted for ascending order
    ranks.sort()
    return ranks
