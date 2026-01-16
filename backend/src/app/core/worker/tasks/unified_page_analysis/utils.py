"""Utility functions for page analysis.

This module contains utility functions for serialization and snapshot info retrieval.
"""

from typing import Any, TypeAlias, Union

from sqlalchemy.ext.asyncio import AsyncSession

from src.app.models.seo import PageSnapshot
from src.app.models.serp import CompetitorSnapshot


Serializable: TypeAlias = Union[
    str,
    int,
    float,
    bool,
    None,
    dict[str, "Serializable"],
    list["Serializable"],
]


def clean_for_serialization(obj: Any, max_depth: int = 5, current_depth: int = 0) -> Serializable:
    """Clean an object to make it serializable, handling BeautifulSoup and other complex types.

    Args:
        obj: Object to clean
        max_depth: Maximum depth to process (to prevent recursion errors)
        current_depth: Current depth in the recursion

    Returns:
        Serializable version of the object
    """
    # Check for recursion depth limit
    if current_depth > max_depth:
        return str(obj)[:100] + "..." if len(str(obj)) > 100 else str(obj)

    if obj is None:
        return None

    # Handle dictionaries
    if isinstance(obj, dict):
        return {k: clean_for_serialization(v, max_depth, current_depth + 1) for k, v in obj.items()}

    # Handle lists and tuples
    if isinstance(obj, (list, tuple)):
        return [clean_for_serialization(item, max_depth, current_depth + 1) for item in obj]

    # Handle BeautifulSoup objects - just convert to string representation
    if hasattr(obj, "find_all") and callable(obj.find_all) and hasattr(obj, "select") and callable(obj.select):
        return str(obj)[:100] + "..." if len(str(obj)) > 100 else str(obj)

    # Handle other complex types that might cause serialization issues
    if not isinstance(obj, (str, int, float, bool, type(None))):
        return str(obj)

    return obj


async def get_snapshot_info(
    session: AsyncSession, snapshot_id: int
) -> tuple[PageSnapshot | CompetitorSnapshot | None, bool]:
    """Get a snapshot by ID and determine if it's a competitor or tracked page snapshot.

    Args:
        session: Database session
        snapshot_id: ID of the snapshot

    Returns:
        tuple[Any, bool]: (snapshot, is_competitor)
    """
    snapshot: PageSnapshot | CompetitorSnapshot | None
    # Try to get PageSnapshot first
    snapshot = await session.get(PageSnapshot, snapshot_id)
    is_competitor = False

    # If not found, try CompetitorSnapshot
    if not snapshot:
        snapshot = await session.get(CompetitorSnapshot, snapshot_id)
        is_competitor = True

    return snapshot, is_competitor
