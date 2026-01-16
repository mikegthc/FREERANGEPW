"""Snapshot processing functions.

This module contains functions for fetching and updating snapshot data in the database.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.db import async_session
from src.app.models.seo import PageSnapshot, SnapshotHeading
from src.app.models.serp import CompetitorHeading, CompetitorPage, CompetitorSnapshot


async def fetch_snapshot_data(snapshot_id: int) -> dict[str, Any] | str:
    """Fetch snapshot data from the database ensuring proper session cleanup.

    Args:
        snapshot_id: ID of the snapshot

    Returns:
        dict with raw_html, url, and is_competitor, or error string
    """
    try:
        # Create a new session
        session: AsyncSession | None = None
        session = async_session()
        try:
            # Begin transaction
            async with session.begin():
                # Try to get PageSnapshot first
                snapshot: CompetitorSnapshot | PageSnapshot | None
                snapshot = await session.get(PageSnapshot, snapshot_id)
                is_competitor = False

                # If not found, try CompetitorSnapshot
                if not snapshot:
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                    is_competitor = True

                if not snapshot:
                    return f"Error: Snapshot {snapshot_id} not found"

                if not snapshot.raw_html or not snapshot.cleaned_html:
                    return f"Error: No HTML content found in snapshot {snapshot_id}"

                # Get the URL based on the snapshot type
                url = ""
                if is_competitor:
                    # Explicitly load competitor_page to avoid lazy loading after session close
                    if hasattr(snapshot, "competitor_page_id") and snapshot.competitor_page_id:
                        competitor_stmt = select(CompetitorPage).where(CompetitorPage.id == snapshot.competitor_page_id)
                        competitor_result = await session.execute(competitor_stmt)
                        competitor_page = competitor_result.scalar_one_or_none()

                        if not competitor_page:
                            return f"Error: Competitor page not found for snapshot {snapshot_id}"
                        url = competitor_page.url
                    else:
                        return f"Error: Competitor page ID not found for snapshot {snapshot_id}"
                else:
                    assert isinstance(snapshot, PageSnapshot)
                    url = snapshot.url

                # Create a completely detached copy of the data we need
                # This ensures no references to the session remain
                result = {
                    "raw_html": snapshot.raw_html,
                    "cleaned_html": snapshot.cleaned_html,
                    "url": url,
                    "is_competitor": is_competitor,
                }

                # Explicitly remove references to database objects
                del snapshot
                if is_competitor and "competitor_page" in locals():
                    del competitor_page

                # Return the detached data
                return result
        finally:
            # Always close the session
            await session.close()
            # Force session cleanup to ensure no lingering references
            session = None
    except Exception as e:
        logger.error(f"Error fetching snapshot {snapshot_id}: {str(e)}", exc_info=True)
        return f"Error: Failed to fetch snapshot: {str(e)}"


async def update_snapshot_with_analysis(
    snapshot_id: int, is_competitor: bool, analysis_results: dict[str, Any], headings_data: list[dict[str, Any]]
) -> dict[str, Any] | str:
    """Update snapshot with analysis results.

    Args:
        snapshot_id: ID of the snapshot
        is_competitor: Whether this is a competitor snapshot
        analysis_results: Analysis results to store
        headings_data: Heading data to store

    Returns:
        Success message or error string
    """
    try:
        # Create a timestamp for all records
        now = datetime.now(UTC)

        # Create a new session
        session: AsyncSession | None = None
        session = async_session()
        try:
            # Begin transaction
            async with session.begin():
                # Get the snapshot
                snapshot: CompetitorSnapshot | PageSnapshot | None
                if is_competitor:
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)

                if not snapshot:
                    return f"Error: Snapshot {snapshot_id} not found during update"

                # Update snapshot with results
                snapshot.content_analysis = analysis_results
                snapshot.analyzed_at = now
                if hasattr(snapshot, "status"):
                    snapshot.status = "analyzed"

                # check for existing headings in db and compare with new headings
                existing_headings: (
                    Sequence[CompetitorHeading] | Sequence[SnapshotHeading]
                )
                if is_competitor:
                    stmt_ch = select(CompetitorHeading).where(
                        CompetitorHeading.competitor_snapshot_id == snapshot_id
                    )
                    results_ch = await session.execute(stmt_ch)
                    existing_headings = results_ch.scalars().all()
                else:
                    stmt_sh = select(SnapshotHeading).where(
                        SnapshotHeading.snapshot_id == snapshot_id
                    )
                    results_sh = await session.execute(stmt_sh)
                    existing_headings = results_sh.scalars().all()
                headings = []
                if not existing_headings:
                    # Create heading records
                    for heading_data in headings_data:
                        heading: CompetitorHeading | SnapshotHeading
                        if is_competitor:
                            heading = CompetitorHeading(
                                competitor_snapshot_id=snapshot_id,
                                level=heading_data["level"],
                                text=heading_data["text"],
                                position=heading_data["position"],
                                created_at=now,
                                updated_at=now,
                                is_deleted=False,
                            )
                        else:
                            heading = SnapshotHeading(
                                snapshot_id=snapshot_id,
                                level=heading_data["level"],
                                text=heading_data["text"],
                                position=heading_data["position"],
                                created_at=now,
                                updated_at=now,
                                is_deleted=False,
                            )
                        session.add(heading)
                        headings.append(heading)
                else:
                    logger.info(
                        f"{('Competitor' if is_competitor else 'Tracked Page')} Snapshot {snapshot_id} already has headings, skipping heading creation"
                    )
                # Update snapshot metadata with headings info
                snapshot.page_metadata = {
                    **(snapshot.page_metadata or {}),
                    "heading_extraction_timestamp": now.isoformat(),
                    "heading_count": len(headings),
                    "heading_structure": "\n".join(
                        [f"H{h.level}: {h.text}" for h in sorted(headings, key=lambda x: x.position)]
                    ),
                }

                # Capture the count before clearing references
                headings_count = len(headings)

                # Explicitly remove references to session-bound objects before commit
                # to avoid any lazy loading after session is closed
                del snapshot
                del headings

                # Return success result with no session dependencies
                return {"status": "success", "headings_count": headings_count}
        finally:
            # Always close the session
            await session.close()
            # Force session cleanup
            session = None
    except Exception as e:
        logger.error(f"Error updating snapshot {snapshot_id} with analysis: {str(e)}", exc_info=True)
        return f"Error: Failed to update snapshot with analysis: {str(e)}"


async def mark_snapshot_analysis_failed(snapshot_id: int, is_competitor: bool, error_message: str) -> None:
    """Mark a snapshot as having failed analysis.

    Args:
        snapshot_id: ID of the snapshot
        is_competitor: Whether this is a competitor snapshot
        error_message: Error message to store
    """
    try:
        # Create a new session
        session: AsyncSession | None = None
        session = async_session()
        try:
            # Begin transaction
            async with session.begin():
                # Get the snapshot
                snapshot: CompetitorSnapshot | PageSnapshot | None
                if is_competitor:
                    snapshot = await session.get(CompetitorSnapshot, snapshot_id)
                else:
                    snapshot = await session.get(PageSnapshot, snapshot_id)

                if snapshot:
                    if hasattr(snapshot, "status"):
                        snapshot.status = "analysis_failed"
                    if hasattr(snapshot, "error_message"):
                        snapshot.error_message = f"Analysis failed: {error_message}"

                    # Explicitly remove reference to session-bound object before commit
                    # to avoid any lazy loading after session is closed
                    del snapshot
                else:
                    # No snapshot found
                    pass
        finally:
            # Always close the session
            await session.close()
            # Force session cleanup
            session = None
    except Exception as e:
        logger.error(f"Failed to update error status for snapshot {snapshot_id}: {str(e)}")
        # We can't do much if this fails
