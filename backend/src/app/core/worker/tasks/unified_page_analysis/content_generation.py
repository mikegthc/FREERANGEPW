"""Content generation functions.

This module contains functions for generating page content from snapshots.
"""

from collections.abc import Sequence
from typing import Any, cast

import lexorank
from loguru import logger
from mistletoe import Document
from mistletoe.block_token import Heading, Paragraph
from mistletoe.span_token import Image
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from thefuzz import fuzz

from src.app.core.utils.common import get_nested
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.models.seo import PageContent, PageSnapshot


def _grab_source_chunk(lines: Sequence[str], start_idx: int | None, next_start_idx: int | None) -> str:
    end_idx = (next_start_idx or len(lines)) - 1
    return "\n".join(lines[start_idx : end_idx + 1]).rstrip()


async def generate_page_content(snapshot_id: int) -> list[PageContent]:
    async with optimized_transaction_pattern() as session:
        snapshot = await session.scalar(
            select(PageSnapshot).options(selectinload(PageSnapshot.headings)).where(PageSnapshot.id == snapshot_id)
        )
        if not snapshot:
            logger.warning(f"Snapshot {snapshot_id} not found for conversion to PageContent")
            return []
        md_text = snapshot.content
        faqs = get_nested(
            snapshot.content_analysis or {},
            ["content_elements", "faqs", "items"],
            default=cast(list[dict[str, Any]], []),
        )
        headings = snapshot.headings
        # --------------------- render markdown → token list -------------------
        doc = Document(md_text)
        lines = md_text.splitlines()

        flat = []
        # --- FAQ detection disabled ---
        # faq_q_first = faqs[0]["question"].strip()
        # faq_a_last = faqs[-1]["answer"].strip()
        # is_faq_section = False
        rank = lexorank.middle(lexorank.Bucket.BUCKET_0)
        assert doc.children is not None
        for i, tok in enumerate(doc.children):
            start = tok.line_number - 1
            next_start = doc.children[i + 1].line_number - 1 if i + 1 < len(doc.children) else None
            content = _grab_source_chunk(lines, start, next_start)
            section_type = tok.__class__.__name__

            # --- FAQ start toggle disabled ---
            # if fuzz.token_sort_ratio(faq_q_first, content) > 97:
            #     is_faq_section = True

            target = None
            # Remove if not is_faq_section and ...
            if isinstance(tok, Heading):
                matched_headings = [h for h in headings if h.level == getattr(tok, "level", None)]
                heading_scores = [(h, fuzz.token_sort_ratio(h.text, content)) for h in matched_headings]
                heading_scores.sort(key=lambda x: x[1], reverse=True)
                if heading_scores and heading_scores[0][1] > 90:
                    target = heading_scores[0][0]

            is_deleted = False
            if isinstance(tok, Paragraph):
                if all(isinstance(child, Image) for child in tok.children):
                    is_deleted = True
                    section_type = "Image"

            # --- FAQ disabled - Always output normal Markdown types/levels ---
            # type="FAQ" if is_faq_section else tok.__class__.__name__,
            # level=None if is_faq_section else getattr(tok, "level", None),
            flat.append(
                PageContent(
                    snapshot_id=snapshot_id,
                    type=section_type,
                    level=getattr(tok, "level", None),
                    position=str(rank),
                    content=content,
                    target=target,
                    is_deleted=is_deleted,
                )
            )

            # --- FAQ end toggle disabled ---
            # if is_faq_section and fuzz.token_sort_ratio(faq_a_last, content) > 70:
            #     is_faq_section = False
            rank = rank.next()
        session.add_all(flat)
        await session.commit()
        logger.info(f"Converted snapshot {snapshot_id} to {len(flat)} PageContent records")

    return flat
