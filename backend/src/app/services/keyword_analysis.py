from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.protocols.document import HasUrl, SupportsKeywordAnalysis
from src.app.crud.brief import crud_brief_competitors
from src.app.crud.competitor_analysis import get_snapshot_analysis
from src.app.models.seo import (
    BriefSection,
    PageSnapshot,
    Placement,
    SnapshotHeading,
)


@dataclass
class KeywordAnalysisBase:
    section_text: str
    display: bool
    keyword_number_1: bool
    competitors: list[dict[str, Any]]
    keyword_placement_suggestions: list[dict[str, Any]]
    has_tracked_pages: bool


async def get_keyword_analysis_base(
    obj: SupportsKeywordAnalysis,
    db: AsyncSession,
) -> KeywordAnalysisBase:
    """
    Build KeywordAnalysisBase for any object that:
    - has analysis_metadata
    - has a focus_keyword
    - has competitor operations
    Optionally, if it also implements HasUrl, tracked-page-based logic
    (domestic_url, keyword placements, etc.) will be used.
    """
    # Basic guards on metadata
    if not obj.analysis_metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    # Domestic analysis / rank (independent of tracked pages)
    domestic_rank = None
    if isinstance(obj, HasUrl):
        domestic_analysis = await get_snapshot_analysis(obj.id, db)
        domestic_rank = domestic_analysis.get("number") or obj.analysis_metadata.get(
            "tracked_page_rank"
        )

    # Section text / display
    stmt_bs = select(BriefSection).where(
        BriefSection.document_id == obj.id,
        BriefSection.name == "keyword_analysis",
    )
    result_bs = await db.execute(stmt_bs)
    section = result_bs.scalar_one_or_none()

    section_text = (
        section.content if section else f"Keyword analysis for '{obj.focus_keyword}'"
    )
    display = section.display if section else True

    # --- Tracked-page–dependent bits are optional ---
    domestic_url: str | None = None
    domestic_name: str = "Allianz"  # your current default
    has_tracked_pages = False
    keyword_placement_suggestions: list[dict[str, Any]] = []

    if isinstance(obj, HasUrl):
        # We only touch URL / tracked pages if the object actually supports HasUrl
        domestic_url = await obj.get_url()

        # Best-effort hostname for domestic name
        if domestic_url:
            try:
                domestic_name = urlparse(domestic_url).netloc or domestic_name
            except Exception:
                logger.warning("Failed to parse domestic_url %s", domestic_url)

        tracked_pages = obj.tracked_pages or []
        if tracked_pages:
            has_tracked_pages = True
            tracked_page = tracked_pages[0]

            # Latest snapshot
            stmt_ps = (
                select(PageSnapshot)
                .where(PageSnapshot.tracked_page_id == tracked_page.id)
                .order_by(PageSnapshot.scraped_at.desc())
                .limit(1)
            )
            result_ps = await db.execute(stmt_ps)
            snapshot = result_ps.scalar_one_or_none()

            # Keyword placement suggestions
            if snapshot:
                grouped_placements: dict[int, dict[str, Any]] = {}

                stmt_p = (
                    select(Placement)
                    .join(
                        SnapshotHeading,
                        Placement.snapshot_heading_id == SnapshotHeading.id,
                    )
                    .join(PageSnapshot, SnapshotHeading.snapshot_id == PageSnapshot.id)
                    .where(PageSnapshot.tracked_page_id == tracked_page.id)
                    .order_by(SnapshotHeading.position, Placement.position)
                )
                result_p = await db.execute(stmt_p)
                all_placements = result_p.scalars().all()

                if all_placements:
                    stmt_ps2 = (
                        select(PageSnapshot)
                        .join(
                            SnapshotHeading,
                            PageSnapshot.id == SnapshotHeading.snapshot_id,
                        )
                        .where(
                            SnapshotHeading.id == all_placements[0].snapshot_heading_id
                        )
                    )
                    results_ps2 = await db.execute(stmt_ps2)
                    snapshot_with_placements = results_ps2.scalar_one_or_none()
                    if not snapshot_with_placements:
                        logger.warning(
                            "No snapshot found for snapshot heading %s",
                            all_placements[0].snapshot_heading_id,
                        )
                    else:
                        stmt_sh = (
                            select(SnapshotHeading)
                            .join(
                                PageSnapshot,
                                SnapshotHeading.snapshot_id == PageSnapshot.id,
                            )
                            .where(
                                PageSnapshot.tracked_page_id == tracked_page.id,
                                PageSnapshot.id == snapshot_with_placements.id,
                            )
                            .order_by(SnapshotHeading.position)
                        )
                        result_sh = await db.execute(stmt_sh)
                        headings = result_sh.scalars().all()
                        for heading in headings:
                            if heading.id not in grouped_placements:
                                grouped_placements[heading.id] = {
                                    "heading_id": heading.id,
                                    "text": heading.text,
                                    "type": f"h{heading.level}",
                                    "suggestions": [],
                                }

                for placement in all_placements:
                    heading = await placement.awaitable_attrs.heading
                    brief_keyword = await placement.awaitable_attrs.brief_keyword
                    keyword = await brief_keyword.awaitable_attrs.keyword

                    if heading.id not in grouped_placements:
                        grouped_placements[heading.id] = {
                            "heading_id": heading.id,
                            "text": heading.text,
                            "type": f"h{heading.level}",
                            "suggestions": [],
                        }

                    grouped_placements[heading.id]["suggestions"].append(
                        {
                            "suggestion": keyword.keyword_text,
                            "number": keyword.volume or 0,
                            "keyword_id": brief_keyword.id,
                            "manual": placement.manual,
                            "placement_id": placement.id,
                        }
                    )

                keyword_placement_suggestions = list(grouped_placements.values())

    # --- Competitors: independent of HasUrl / tracked pages ---
    competitors = await crud_brief_competitors.get_primary_competitors(
        db, document_id=obj.id
    )
    if not competitors:
        logger.warning("No competitors found for document %s", obj.id)

    competitors_dicts: list[dict[str, Any]] = [
        {
            "position": c.competitor_page.page_metadata.get("position") if c.competitor_page.page_metadata else None,
            "name": c.competitor_page.domain,
            "url": c.competitor_page.url,
            "domestic": False,
        }
        for c in competitors
    ]

    if not isinstance(obj, HasUrl):
        # If we don't have HasUrl, we can't do domestic logic
        competitors_dicts = sorted(
            competitors_dicts, key=lambda c: c["position"] or float("inf")
        )[:10]
    else:
        competitors_dicts = sorted(
            competitors_dicts, key=lambda c: c["position"] or float("inf")
        )[: min(5, max(1, domestic_rank - 1 if domestic_rank else 1))]

    domestic_is_in_competitors = False
    if domestic_url:
        for i, competitor in enumerate(competitors_dicts):
            if (
                domestic_name.lower() == competitor["name"].lower()
                or competitor["url"] == domestic_url
            ):
                competitor["domestic"] = True
                domestic_is_in_competitors = True
                competitors_dicts = competitors_dicts[: i + 1]
                break

    # If we *do* know domestic url + rank but it wasn't already in competitors
    if not domestic_is_in_competitors and domestic_url and domestic_rank:
        competitors_dicts.append(
            {
                "position": domestic_rank,
                "name": domestic_name,
                "url": domestic_url,
                "domestic": True,
            }
        )

    return KeywordAnalysisBase(
        section_text=section_text,
        display=display,
        keyword_number_1=False,
        competitors=competitors_dicts,
        keyword_placement_suggestions=keyword_placement_suggestions,
        has_tracked_pages=has_tracked_pages,
    )
