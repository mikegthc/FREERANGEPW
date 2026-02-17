import re
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException
from loguru import logger
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.app.core.schemas import ErrorCode, ErrorDetail
from src.app.core.utils.common import get_nested
from src.app.models.seo import (
    Brief,
    BriefSection,
    Document,
    PerformanceMetrics,
    SnapshotHeading,
)
from src.app.models.tracked_page import TrackedPage
from src.app.schemas.competitor_analysis import Competitor, CompetitorAnalysisInBrief


async def get_document_by_id(document_id: int, db: AsyncSession) -> dict[str, Any] | None:
    """Get document by ID."""
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.is_deleted == False)
    )
    document = result.scalar_one_or_none()

    if not document:
        return None

    # Convert to dict
    document_dict = {
        "id": document.id,
        "title": document.title,
        "description": document.description,
        "status": document.status,
        "focus_keyword": document.focus_keyword,
        "keyword": document.focus_keyword,  # For compatibility with legacy system
    }

    return document_dict


async def get_section_texts(document_id: int, db: AsyncSession) -> dict[str, str]:
    """Get section texts for a document."""
    result = await db.execute(
        select(BriefSection).where(
            BriefSection.document_id == document_id,
            BriefSection.name == "competitor_analysis",
        )
    )
    section = result.scalar_one_or_none()

    if not section:
        return {}

    return {"competitor_analysis_text": section.content}


async def get_section_display_status(document_id: int, db: AsyncSession) -> dict[str, bool]:
    """Get display status for competitor analysis section."""
    result = await db.execute(
        select(BriefSection).where(
            BriefSection.document_id == document_id,
            BriefSection.name == "competitor_analysis",
        )
    )
    section = result.scalar_one_or_none()

    if not section:
        return {"competitor_analysis_section": True}

    return {"competitor_analysis_section": section.display}


async def get_competitors_by_document(
    document_id: int, db: AsyncSession
) -> list[dict[str, Any]]:
    """Get competitors for a document with their associated data."""
    # Query brief competitors and join with competitor page and snapshot data
    query = text(
        """
    SELECT
        cs.id,
        bc.id as brief_competitor_id,
        cp.url,
        'article' as page_type,
        COALESCE(cs.content_analysis->'seo_metrics'->'meta_tags'->>'title', cs.page_metadata->>'title', '') as title,
        COALESCE(cs.content_analysis->'content_elements'->'links'->>'external_count', '0')::int as external_links,
        COALESCE(cs.content_analysis->'content_elements'->'links'->>'internal_count', '0')::int as internal_links,
        cp.page_metadata as page_metadata,
        COALESCE(cs.content_analysis->'seo_metrics'->'meta_tags'->>'description', cs.page_metadata->>'meta_description', '') as meta_description,
        '' as key_findings,
        cs.updated_at::text as last_modified,
        COALESCE(cs.content_analysis->'content_elements'->'faqs'->>'items', '') as faqs,
        cs.created_at::text as date_created,
        '' as cta_position,
        COALESCE(cs.content_analysis->'seo_metrics'->>'word_count', '0')::int as word_count,
        cp.domain as name,
        bc.latest_rank as ranking,
        COALESCE(cs.content_analysis->'content_elements'->'images'->>'details', '') as images,
        cp.url,
        COALESCE(cs.content_analysis->'content_elements'->'tables'->>'details', '') as tables,
        cs.error_message as snapshot_error_message,
        bc.is_primary as position,
        TRUE as domestic,
        (
            SELECT
                COALESCE(
                    jsonb_agg(
                        jsonb_build_object(
                            'level', ch.level,
                            'text', ch.text,
                            'position', ch.position
                        )
                        ORDER BY ch.position
                    ),
                    jsonb_build_object(
                        'h1_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h1_count', '0'),
                        'h2_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h2_count', '0'),
                        'h3_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h3_count', '0'),
                        'h4_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h4_count', '0'),
                        'h5_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h5_count', '0'),
                        'h6_count', COALESCE(cs.content_analysis->'seo_metrics'->'heading_structure'->>'h6_count', '0')
                    )
                )
            FROM competitor_headings ch
            WHERE ch.competitor_snapshot_id = cs.id AND ch.is_deleted = FALSE
        ) as heading_structure,
        cs.content_analysis as content_analysis,
        bc.ai_insights as ai_insights
    FROM brief_competitors bc
    JOIN competitor_pages cp ON cp.id = bc.competitor_page_id
    LEFT JOIN LATERAL (
        SELECT * FROM competitor_snapshots
        WHERE competitor_page_id = cp.id
        ORDER BY created_at DESC
        LIMIT 1
    ) cs ON TRUE
    WHERE bc.document_id = :document_id
    ORDER BY bc.latest_rank DESC
    """
    )

    result = await db.execute(query, {"document_id": document_id})
    rows = result.fetchall()

    if not rows:
        return []

    # Convert rows to list of dicts
    competitors = []
    for row in rows:
        # Use _mapping to convert row to dict
        competitor_dict = dict(row._mapping)
        # Add default values for any missing or None fields
        defaults = {
            "title": "",
            "meta_description": "",
            "page_type": competitor_dict.get("page_type", "article"),
            "key_findings": "",
            "cta_position": "",
            "faqs": competitor_dict.get("faqs", ""),
            "tables": competitor_dict.get("tables", ""),
            "images": competitor_dict.get("images", ""),
            "external_links": competitor_dict.get("external_links", 0),
            "internal_links": competitor_dict.get("internal_links", 0),
            "word_count": competitor_dict.get("word_count", 0),
            "page_metadata": {},
            "domestic": True,
            "number": get_nested(competitor_dict, ["page_metadata", "position"]),
            "heading_structure": competitor_dict.get("heading_structure", "{}"),
        }

        # Apply defaults for any missing values
        for key, default_value in defaults.items():
            if key not in competitor_dict or competitor_dict[key] is None:
                competitor_dict[key] = default_value

        # Ensure ranking is set to an integer value
        if "ranking" not in competitor_dict or competitor_dict["ranking"] is None:
            # Use latest_rank if available, otherwise use position or default to 0
            competitor_dict["ranking"] = get_nested(competitor_dict, ["page_metadata", "position"], 0)

        # Convert page_metadata from string to dict if needed
        if isinstance(competitor_dict.get("page_metadata"), str):
            import json

            try:
                competitor_dict["page_metadata"] = json.loads(competitor_dict["page_metadata"])
            except:
                competitor_dict["page_metadata"] = {}

        # Ensure title and meta_description are properly extracted from page_metadata
        if not competitor_dict.get("title") or competitor_dict["title"] == "":
            if isinstance(competitor_dict.get("page_metadata"), dict):
                competitor_dict["title"] = competitor_dict["page_metadata"].get("title", "No title available")
            # Try to get from content_analysis if available
            if isinstance(competitor_dict.get("content_analysis"), dict):
                meta_tags: dict[str, Any] = get_nested(
                    competitor_dict, ["content_analysis", "seo_metrics", "meta_tags"], {}
                )
                if meta_tags and meta_tags.get("title"):
                    competitor_dict["title"] = meta_tags.get("title")

        if not competitor_dict.get("meta_description") or competitor_dict["meta_description"] == "":
            if isinstance(competitor_dict.get("page_metadata"), dict):
                competitor_dict["meta_description"] = get_nested(
                    competitor_dict, ["page_metadata", "meta_description"], "No meta description available"
                )
            # Try to get from content_analysis if available
            if isinstance(competitor_dict.get("content_analysis"), dict):
                meta_tags = get_nested(competitor_dict, ["content_analysis", "seo_metrics", "meta_tags"], {})
                if meta_tags and meta_tags.get("description"):
                    competitor_dict["meta_description"] = meta_tags.get("description")

        # Process heading structure
        if isinstance(competitor_dict.get("heading_structure"), dict):
            # Already a JSON object with counts, convert to array format with actual headings if possible
            heading_data = competitor_dict["heading_structure"]

            # Check if we have actual heading data from the database
            if "h1_count" in heading_data:
                # We only have counts, create placeholder entries
                headings_array = []

                # Query the actual headings from the database
                headings_query = text("""
                SELECT level, text, position
                FROM competitor_headings
                WHERE competitor_snapshot_id = :snapshot_id AND is_deleted = FALSE
                ORDER BY position
                """)

                try:
                    headings_result = await db.execute(headings_query, {"snapshot_id": competitor_dict["id"]})
                    headings_rows = headings_result.fetchall()

                    if headings_rows:
                        # We have actual headings from the database
                        for heading_row in headings_rows:
                            headings_array.append(
                                {"level": heading_row.level, "text": heading_row.text, "position": heading_row.position}
                            )
                    else:
                        # No actual headings found, use counts to create placeholders
                        for h_type in range(1, 7):
                            key = f"h{h_type}_count"
                            count = int(heading_data.get(key, "0"))
                            if count > 0:
                                # Try to get actual headings from content_analysis if available
                                actual_headings = []
                                if isinstance(competitor_dict.get("content_analysis"), dict):
                                    content_headings = (
                                        competitor_dict["content_analysis"]
                                        .get("content_elements", {})
                                        .get("headings", {})
                                        .get("items", [])
                                    )
                                    if isinstance(content_headings, list):
                                        for heading in content_headings:
                                            if isinstance(heading, dict) and heading.get("level") == h_type:
                                                actual_headings.append(heading.get("text", ""))

                                # Create entries with actual headings if available, otherwise use placeholders
                                for i in range(count):
                                    if i < len(actual_headings) and actual_headings[i]:
                                        heading_text = actual_headings[i]

                                        headings_array.append(
                                            {"level": h_type, "text": heading_text, "position": len(headings_array)}
                                        )
                except Exception as e:
                    logger.error(f"Error processing headings for competitor {competitor_dict['id']}: {str(e)}")
                    # Continue with empty headings
                    headings_array = []
                finally:
                    competitor_dict["heading_structure"] = headings_array

        elif isinstance(competitor_dict.get("heading_structure"), str):
            import json

            try:
                # Try to parse as JSON
                heading_data = json.loads(competitor_dict["heading_structure"])

                # Check if it's an array of heading objects
                if isinstance(heading_data, list):
                    # Already in the correct format, keep as is
                    competitor_dict["heading_structure"] = heading_data
                else:
                    # It's the fallback object with counts, convert to array format
                    headings_array = []

                    # Query the actual headings from the database
                    headings_query = text("""
                    SELECT level, text, position
                    FROM competitor_headings
                    WHERE competitor_snapshot_id = :snapshot_id AND is_deleted = FALSE
                    ORDER BY position
                    """)

                    try:
                        headings_result = await db.execute(headings_query, {"snapshot_id": competitor_dict["id"]})
                        headings_rows = headings_result.fetchall()

                        if headings_rows:
                            # We have actual headings from the database
                            for heading_row in headings_rows:
                                headings_array.append(
                                    {
                                        "level": heading_row.level,
                                        "text": heading_row.text,
                                        "position": heading_row.position,
                                    }
                                )
                        else:
                            # No actual headings found, use counts to create placeholders
                            # Try to get actual headings from content_analysis if available
                            actual_headings_by_level: dict[int, list[str]] = {}
                            if isinstance(competitor_dict.get("content_analysis"), dict):
                                content_headings = (
                                    competitor_dict["content_analysis"]
                                    .get("content_elements", {})
                                    .get("headings", {})
                                    .get("items", [])
                                )
                                if isinstance(content_headings, list):
                                    for heading in content_headings:
                                        if isinstance(heading, dict) and "level" in heading and "text" in heading:
                                            level = heading["level"]
                                            if level not in actual_headings_by_level:
                                                actual_headings_by_level[level] = []
                                            actual_headings_by_level[level].append(heading["text"])

                            for h_type in range(1, 7):
                                key = f"h{h_type}_count"
                                count = int(heading_data.get(key, "0"))
                                if count > 0:
                                    # Create entries with actual headings if available, otherwise use placeholders
                                    actual_headings = actual_headings_by_level.get(h_type, [])
                                    for i in range(count):
                                        if i < len(actual_headings) and actual_headings[i]:
                                            heading_text = actual_headings[i]

                                            headings_array.append(
                                                {"level": h_type, "text": heading_text, "position": len(headings_array)}
                                            )
                    except Exception as e:
                        logger.error(f"Error processing headings for competitor {competitor_dict['id']}: {str(e)}")
                        # Continue with empty headings
                        headings_array = []
                    finally:
                        competitor_dict["heading_structure"] = headings_array
            except:
                # Try to get from content_analysis if available
                try:
                    if isinstance(competitor_dict.get("content_analysis"), dict):
                        heading_data: dict[str, Any] = get_nested(
                            competitor_dict, ["content_analysis", "seo_metrics", "heading_structure"], {}
                        )

                        # Query the actual headings from the database
                        headings_query = text("""
                        SELECT level, text, position
                        FROM competitor_headings
                        WHERE competitor_snapshot_id = :snapshot_id AND is_deleted = FALSE
                        ORDER BY position
                        """)

                        headings_array = []

                        try:
                            headings_result = await db.execute(headings_query, {"snapshot_id": competitor_dict["id"]})
                            headings_rows = headings_result.fetchall()

                            if headings_rows:
                                # We have actual headings from the database
                                for heading_row in headings_rows:
                                    headings_array.append(
                                        {
                                            "level": heading_row.level,
                                            "text": heading_row.text,
                                            "position": heading_row.position,
                                        }
                                    )
                            else:
                                # No actual headings found, use counts to create placeholders
                                content_headings = (
                                    competitor_dict["content_analysis"]
                                    .get("content_elements", {})
                                    .get("headings", {})
                                    .get("items", [])
                                )

                                actual_headings_by_level = {}

                                # Extract actual headings if available
                                if isinstance(content_headings, list):
                                    for heading in content_headings:
                                        if isinstance(heading, dict) and "level" in heading and "text" in heading:
                                            level = heading["level"]
                                            if level not in actual_headings_by_level:
                                                actual_headings_by_level[level] = []
                                            actual_headings_by_level[level].append(heading["text"])

                                # Add each heading type with its count
                                for h_type in range(1, 7):
                                    key = f"h{h_type}_count"
                                    count = int(heading_data.get(key, 0))
                                    if count > 0:
                                        # Create entries with actual headings if available, otherwise use placeholders
                                        actual_headings = actual_headings_by_level.get(h_type, [])
                                        for i in range(count):
                                            if i < len(actual_headings) and actual_headings[i]:
                                                heading_text = actual_headings[i]

                                                headings_array.append(
                                                    {
                                                        "level": h_type,
                                                        "text": heading_text,
                                                        "position": len(headings_array),
                                                    }
                                                )
                        except Exception as e:
                            logger.error(f"Error processing headings for competitor {competitor_dict['id']}: {str(e)}")
                            # Continue with empty headings
                            headings_array = []
                        finally:
                            competitor_dict["heading_structure"] = headings_array
                    else:
                        # Default empty array
                        competitor_dict["heading_structure"] = []
                except:
                    # Default empty array
                    competitor_dict["heading_structure"] = []
        else:
            # Try to get from content_analysis if available
            try:
                if isinstance(competitor_dict.get("content_analysis"), dict):
                    heading_data = get_nested(
                        competitor_dict, ["content_analysis", "seo_metrics", "heading_structure"], {}
                    )

                    # Query the actual headings from the database
                    headings_query = text("""
                    SELECT level, text, position
                    FROM competitor_headings
                    WHERE competitor_snapshot_id = :snapshot_id AND is_deleted = FALSE
                    ORDER BY position
                    """)

                    headings_array = []

                    try:
                        headings_result = await db.execute(headings_query, {"snapshot_id": competitor_dict["id"]})
                        headings_rows = headings_result.fetchall()

                        if headings_rows:
                            # We have actual headings from the database
                            for heading_row in headings_rows:
                                headings_array.append(
                                    {
                                        "level": heading_row.level,
                                        "text": heading_row.text,
                                        "position": heading_row.position,
                                    }
                                )
                        else:
                            # No actual headings found, use counts to create placeholders
                            content_headings = (
                                competitor_dict["content_analysis"]
                                .get("content_elements", {})
                                .get("headings", {})
                                .get("items", [])
                            )

                            actual_headings_by_level = {}

                            # Extract actual headings if available
                            if isinstance(content_headings, list):
                                for heading in content_headings:
                                    if isinstance(heading, dict) and "level" in heading and "text" in heading:
                                        level = heading["level"]
                                        if level not in actual_headings_by_level:
                                            actual_headings_by_level[level] = []
                                        actual_headings_by_level[level].append(heading["text"])

                            # Add each heading type with its count
                            for h_type in range(1, 7):
                                key = f"h{h_type}_count"
                                count = int(heading_data.get(key, 0))
                                if count > 0:
                                    # Create entries with actual headings if available, otherwise use placeholders
                                    actual_headings = actual_headings_by_level.get(h_type, [])
                                    for i in range(count):
                                        if i < len(actual_headings) and actual_headings[i]:
                                            heading_text = actual_headings[i]

                                            headings_array.append(
                                                {"level": h_type, "text": heading_text, "position": len(headings_array)}
                                            )
                    except Exception as e:
                        logger.error(f"Error processing headings for competitor {competitor_dict['id']}: {str(e)}")
                        # Continue with empty headings
                        headings_array = []
                    finally:
                        competitor_dict["heading_structure"] = headings_array
                else:
                    # Default empty array
                    competitor_dict["heading_structure"] = []
            except:
                # Default empty array
                competitor_dict["heading_structure"] = []

        # Format FAQs in a more readable way
        if competitor_dict.get("faqs"):
            import json

            try:
                faqs_data = json.loads(competitor_dict["faqs"])
                if isinstance(faqs_data, list) and faqs_data:
                    formatted_faqs = []
                    for i, faq in enumerate(faqs_data):
                        if isinstance(faq, dict):
                            question = faq.get("question", "")
                            answer = faq.get("answer", "")
                            if question and answer:
                                formatted_faqs.append(f"**Q{i + 1}: {question}**\n\n{answer}\n")

                    if formatted_faqs:
                        competitor_dict["faqs"] = "\n".join(formatted_faqs)
                        # Add FAQ count
                        competitor_dict["faq_count"] = len(formatted_faqs)
                    else:
                        competitor_dict["faqs"] = "No FAQs found"
                        competitor_dict["faq_count"] = 0
                else:
                    competitor_dict["faqs"] = "No FAQs found"
                    competitor_dict["faq_count"] = 0
            except:
                # Try to get from content_analysis if available
                try:
                    if isinstance(competitor_dict.get("content_analysis"), dict):
                        faqs_data = (
                            competitor_dict["content_analysis"]
                            .get("content_elements", {})
                            .get("faqs", {})
                            .get("items", [])
                        )
                        if isinstance(faqs_data, list) and faqs_data:
                            formatted_faqs = []
                            for i, faq in enumerate(faqs_data):
                                if isinstance(faq, dict):
                                    question = faq.get("question", "")
                                    answer = faq.get("answer", "")
                                    if question and answer:
                                        formatted_faqs.append(f"**Q{i + 1}: {question}**\n\n{answer}\n")

                            if formatted_faqs:
                                competitor_dict["faqs"] = "\n".join(formatted_faqs)
                                competitor_dict["faq_count"] = len(formatted_faqs)
                            else:
                                competitor_dict["faqs"] = "No FAQs found"
                                competitor_dict["faq_count"] = 0
                        else:
                            competitor_dict["faqs"] = "No FAQs found"
                            competitor_dict["faq_count"] = 0
                    else:
                        competitor_dict["faqs"] = "No FAQs found"
                        competitor_dict["faq_count"] = 0
                except:
                    # If parsing fails, keep as is or set a default message
                    if not competitor_dict["faqs"]:
                        competitor_dict["faqs"] = "No FAQs found"
                    competitor_dict["faq_count"] = 0
        else:
            # Try to get from content_analysis if available
            try:
                if isinstance(competitor_dict.get("content_analysis"), dict):
                    faqs_data = get_nested(
                        competitor_dict, ["content_analysis", "content_elements", "faqs", "items"], []
                    )
                    if isinstance(faqs_data, list) and faqs_data:
                        formatted_faqs = []
                        for i, faq in enumerate(faqs_data):
                            if isinstance(faq, dict):
                                question = faq.get("question", "")
                                answer = faq.get("answer", "")
                                if question and answer:
                                    formatted_faqs.append(f"**Q{i + 1}: {question}**\n\n{answer}\n")

                        if formatted_faqs:
                            competitor_dict["faqs"] = "\n".join(formatted_faqs)
                            competitor_dict["faq_count"] = len(formatted_faqs)
                        else:
                            competitor_dict["faqs"] = "No FAQs found"
                            competitor_dict["faq_count"] = 0
                    else:
                        competitor_dict["faqs"] = "No FAQs found"
                        competitor_dict["faq_count"] = 0
                else:
                    competitor_dict["faqs"] = "No FAQs found"
                    competitor_dict["faq_count"] = 0
            except:
                competitor_dict["faqs"] = "No FAQs found"
                competitor_dict["faq_count"] = 0

        # Format images in a more readable way - only send count, not details
        if competitor_dict.get("images"):
            import json

            try:
                images_data = json.loads(competitor_dict["images"])
                if isinstance(images_data, list) and images_data:
                    image_count = len(images_data)
                    competitor_dict["images"] = f"{image_count}"
                    competitor_dict["image_count"] = image_count
                else:
                    competitor_dict["images"] = "No images found"
                    competitor_dict["image_count"] = 0
            except:
                # If parsing fails, try to get the count from content_analysis
                try:
                    if isinstance(competitor_dict.get("content_analysis"), dict):
                        image_count = (
                            competitor_dict["content_analysis"]
                            .get("content_elements", {})
                            .get("images", {})
                            .get("count", 0)
                        )
                        if image_count > 0:
                            competitor_dict["images"] = f"{image_count}"
                            competitor_dict["image_count"] = image_count
                        else:
                            competitor_dict["images"] = "No images found"
                            competitor_dict["image_count"] = 0
                    else:
                        competitor_dict["images"] = "No images found"
                        competitor_dict["image_count"] = 0
                except:
                    competitor_dict["images"] = "No images found"
                    competitor_dict["image_count"] = 0
        else:
            # Try to get from content_analysis if available
            try:
                if isinstance(competitor_dict.get("content_analysis"), dict):
                    image_count = (
                        competitor_dict["content_analysis"]
                        .get("content_elements", {})
                        .get("images", {})
                        .get("count", 0)
                    )
                    if image_count > 0:
                        competitor_dict["images"] = f"{image_count}"
                        competitor_dict["image_count"] = image_count
                    else:
                        competitor_dict["images"] = "No images found"
                        competitor_dict["image_count"] = 0
                else:
                    competitor_dict["images"] = "No images found"
                    competitor_dict["image_count"] = 0
            except:
                competitor_dict["images"] = "No images found"
                competitor_dict["image_count"] = 0

        # Format tables in a more readable way - only send count, not details
        if competitor_dict.get("tables"):
            import json

            try:
                tables_data = json.loads(competitor_dict["tables"])
                if isinstance(tables_data, list) and tables_data:
                    table_count = len(tables_data)
                    competitor_dict["tables"] = f"{table_count} table{'s' if table_count > 1 else ''}"
                    competitor_dict["table_count"] = table_count
                else:
                    competitor_dict["tables"] = "No tables found"
                    competitor_dict["table_count"] = 0
            except:
                # If parsing fails, try to get from content_analysis
                try:
                    if isinstance(competitor_dict.get("content_analysis"), dict):
                        tables_data = (
                            competitor_dict["content_analysis"]
                            .get("content_elements", {})
                            .get("tables", {})
                            .get("details", [])
                        )
                        if isinstance(tables_data, list) and tables_data:
                            table_count = len(tables_data)
                            competitor_dict["tables"] = f"{table_count} table{'s' if table_count > 1 else ''}"
                            competitor_dict["table_count"] = table_count
                        else:
                            competitor_dict["tables"] = "No tables found"
                            competitor_dict["table_count"] = 0
                    else:
                        competitor_dict["tables"] = "No tables found"
                        competitor_dict["table_count"] = 0
                except:
                    competitor_dict["tables"] = "No tables found"
                    competitor_dict["table_count"] = 0
        else:
            # Try to get from content_analysis if available
            try:
                if isinstance(competitor_dict.get("content_analysis"), dict):
                    tables_data = (
                        competitor_dict["content_analysis"]
                        .get("content_elements", {})
                        .get("tables", {})
                        .get("details", [])
                    )
                    if isinstance(tables_data, list) and tables_data:
                        table_count = len(tables_data)
                        competitor_dict["tables"] = f"{table_count} table{'s' if table_count > 1 else ''}"
                        competitor_dict["table_count"] = table_count
                    else:
                        competitor_dict["tables"] = "No tables found"
                        competitor_dict["table_count"] = 0
                else:
                    competitor_dict["tables"] = "No tables found"
                    competitor_dict["table_count"] = 0
            except:
                competitor_dict["tables"] = "No tables found"
                competitor_dict["table_count"] = 0

        # Generate key findings if not present
        if not competitor_dict.get("key_findings") or competitor_dict["key_findings"] == "":
            # Extract heading data
            heading_counts = {}
            if isinstance(competitor_dict.get("content_analysis"), dict):
                heading_data = get_nested(competitor_dict, ["content_analysis", "seo_metrics", "heading_structure"], {})
                for h_type in range(1, 7):
                    key = f"h{h_type}_count"
                    count = heading_data.get(key, 0)
                    if int(count) > 0:
                        heading_counts[f"h{h_type}"] = int(count)
            elif isinstance(competitor_dict.get("heading_structure"), str):
                for line in competitor_dict["heading_structure"].split("\n"):
                    if line.startswith("**H") and ":**" in line:
                        h_type = line[2]  # Extract the heading level (1-6)
                        count = line.split(":**")[1].strip()
                        heading_counts[f"h{h_type}"] = int(count)

            # Count images, tables, and FAQs
            image_count = 0
            if isinstance(competitor_dict.get("content_analysis"), dict):
                image_count = get_nested(
                    competitor_dict, ["content_analysis", "content_elements", "images", "count"], 0
                )
            elif competitor_dict.get("images") and competitor_dict["images"] != "No images found":
                # Try to extract count from the images string
                try:
                    image_count = int(competitor_dict["images"])
                except:
                    image_count = 0

            table_count = 0
            if isinstance(competitor_dict.get("content_analysis"), dict):
                table_count = get_nested(
                    competitor_dict, ["content_analysis", "content_elements", "tables", "count"], 0
                )
            elif competitor_dict.get("tables") and competitor_dict["tables"] != "No tables found":
                # Count the number of table entries
                table_count = len(competitor_dict["tables"].split("\n"))

            faq_count = 0
            if isinstance(competitor_dict.get("content_analysis"), dict):
                faq_count = get_nested(competitor_dict, ["content_analysis", "content_elements", "faqs", "count"], 0)
            elif competitor_dict.get("faqs") and competitor_dict["faqs"] != "No FAQs found":
                # Count the number of FAQ entries
                faq_count = len(competitor_dict["faqs"].split("**Q"))
                if faq_count > 0:
                    faq_count -= 1  # Adjust for the split

            # Get internal and external links
            internal_links = competitor_dict.get("internal_links", 0)
            external_links = competitor_dict.get("external_links", 0)

            # Get word count
            word_count = competitor_dict.get("word_count", 0)
            if isinstance(competitor_dict.get("content_analysis"), dict):
                word_count_from_analysis: int | None = get_nested(
                    competitor_dict, ["content_analysis", "seo_metrics", "word_count"]
                )
                if word_count_from_analysis:
                    word_count = word_count_from_analysis

            # Generate key findings
            findings = []

            # Word count
            if word_count > 0:
                findings.append(f"- Content length: **{word_count} words**")

            # Heading structure
            if heading_counts:
                h1_count = heading_counts.get("h1", 0)
                h2_count = heading_counts.get("h2", 0)
                h3_count = heading_counts.get("h3", 0)

                if h1_count > 0:
                    findings.append(f"- Uses **{h1_count} H1** heading{'s' if h1_count > 1 else ''}")
                if h2_count > 0:
                    findings.append(f"- Contains **{h2_count} H2** heading{'s' if h2_count > 1 else ''}")
                if h3_count > 0:
                    findings.append(f"- Includes **{h3_count} H3** heading{'s' if h3_count > 1 else ''}")

            # Media elements
            if image_count > 0:
                findings.append(f"- Contains **{image_count} image{'s' if image_count > 1 else ''}**")
            if table_count > 0:
                findings.append(f"- Uses **{table_count} table{'s' if table_count > 1 else ''}**")
            if faq_count > 0:
                findings.append(f"- Includes **{faq_count} FAQ{'s' if faq_count > 1 else ''}**")

            # Links
            if internal_links > 0:
                findings.append(f"- Contains **{internal_links} internal link{'s' if internal_links > 1 else ''}**")
            if external_links > 0:
                findings.append(f"- Contains **{external_links} external link{'s' if external_links > 1 else ''}**")

            # Combine findings
            if findings:
                competitor_dict["key_findings"] = "\n".join(findings)
            else:
                competitor_dict["key_findings"] = "No key findings available"

        # Remove content_analysis from the response to reduce payload size
        if "content_analysis" in competitor_dict:
            del competitor_dict["content_analysis"]

        # Process AI insights if available - simplify from JSON to string
        if "ai_insights" in competitor_dict and competitor_dict["ai_insights"]:
            try:
                # If ai_insights is a string (JSON string), parse it
                if isinstance(competitor_dict["ai_insights"], str):
                    import json

                    ai_insights = json.loads(competitor_dict["ai_insights"])
                else:
                    ai_insights = competitor_dict["ai_insights"]

                # Check if using legacy format
                if ai_insights.get("legacy_format"):
                    competitor_dict["ai_insights"] = ai_insights.get("summary", "")
                # Extract the summary from the AI insights
                elif "summary" in ai_insights:
                    summary = ai_insights["summary"]
                    # If summary is a list, join it with newlines
                    if isinstance(summary, list):
                        competitor_dict["ai_insights"] = "\n\n".join(summary)
                    else:
                        competitor_dict["ai_insights"] = str(summary)
                else:
                    # Fallback to a string representation of the whole object
                    competitor_dict["ai_insights"] = str(ai_insights)
            except Exception:
                # If any error occurs, convert the whole object to string
                if isinstance(competitor_dict["ai_insights"], dict):
                    competitor_dict["ai_insights"] = str(competitor_dict["ai_insights"])

        competitors.append(competitor_dict)

    return sorted(competitors, key=lambda x: x["number"])


async def get_competitor_analysis(document_id: int, db: AsyncSession) -> CompetitorAnalysisInBrief:
    """Get competitor analysis for a document.

    Args:
        document_id: ID of the document/brief
        db: Database session

    Returns:
        CompetitorAnalysisResponse: Response schema with competitor analysis data

    Raises:
        HTTPException: If document is not found or there's an error processing the request
    """
    # Ensure the document exists
    document = await get_document_by_id(document_id, db)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Retrieve section texts for competitor analysis
    section_texts = await get_section_texts(document_id, db)

    # Use existing competitor_analysis_text or provide a default based on the document keyword
    section_text = section_texts.get("competitor_analysis_text")
    if not section_text:
        keyword = document.get("focus_keyword", "your keyword")
        section_text = (
            f"This section provides a comparative analysis of the top-ranking pages for '{keyword}'. "
            "It offers an overview of how competitors structure their content and use various elements to enhance SEO performance, "
            "highlighting successful strategies across the top pages."
        )

    # Get display toggle status for the competitor analysis section
    display_status = await get_section_display_status(document_id, db)
    display = display_status.get("competitor_analysis_section", True)

    # Retrieve competitor data from the database
    competitors = await get_competitors_by_document(document_id, db)

    # Process competitors to format the error response
    _HTTP_ERR_RE = re.compile(
        r"^HTTP error (\d{3}): (?:Client|Server) error '([^']+)' for url",  # captures code and text
        re.IGNORECASE,
    )
    for competitor in competitors:
        errors = []
        if snapshot_error_message := competitor.get("snapshot_error_message"):
            if err_msg := _HTTP_ERR_RE.match(snapshot_error_message):
                _, status_text = err_msg.groups()
                snapshot_error_message = (
                    f"Scraping {competitor.get('url', 'the page')} failed with HTTP error '{status_text}'."
                )
            error = ErrorDetail(
                code=ErrorCode.SNAPSHOT_ERROR,
                message=snapshot_error_message,
            )
            errors.append(error)
        if errors:
            competitor["errors"] = errors

    competitor_models = [Competitor(**competitor) for competitor in competitors]

    # Return response
    return CompetitorAnalysisInBrief(display=display, section_text=section_text, competitors=competitor_models)


async def get_snapshot_analysis(brief_id: int, db: AsyncSession) -> dict:
    # Ensure the brief exists
    stmt_b = (
        select(Brief).where(Brief.id == brief_id, Brief.is_deleted == False).options(selectinload(Brief.tracked_pages))
    )
    result_b = await db.execute(stmt_b)
    brief = result_b.scalar_one_or_none()
    if not brief:
        raise HTTPException(status_code=404, detail="Brief not found")

    ranking = 0
    tracked_page = None
    page_url = ""
    page_type = ""

    if brief.tracked_pages:
        # Get the first tracked page (assuming one brief is associated with one primary page)
        tracked_page = brief.tracked_pages[0] if brief.tracked_pages else None
        tracked_page_id = tracked_page.id if tracked_page else None

        # Get the URL from tracked page
        if tracked_page:
            page_url = tracked_page.main_url
            page_type = tracked_page.page_type.value if tracked_page.page_type else ""

        if tracked_page_id:
            # Query for the latest performance metrics
            stmt_pm = (
                select(PerformanceMetrics)
                .where(PerformanceMetrics.tracked_page_id == tracked_page_id)
                .order_by(PerformanceMetrics.date.desc())
                .limit(1)
            )

            result_pm = await db.execute(stmt_pm)
            latest_metrics = result_pm.scalar_one_or_none()

            if latest_metrics:
                ranking = int(latest_metrics.position)  # Convert position to ranking

    # get pageSnapshot by brief_id
    results = await db.execute(
        select(TrackedPage)
        .where(TrackedPage.document_id == brief_id)
        .options(selectinload(TrackedPage.snapshots))
    )
    tracked_page = results.scalar_one_or_none()
    if not tracked_page:
        raise HTTPException(status_code=404, detail="No tracked pages found for this brief")
    if not tracked_page.snapshots:
        raise HTTPException(
            status_code=404, detail="No snapshots found for the tracked page"
        )
    snapshot = tracked_page.snapshots[0]
    # logger.debug(snapshot.content_analysis)
    content_analysis = snapshot.content_analysis or {}
    seo_metrics = content_analysis.get("seo_metrics", {})
    content_elements = content_analysis.get("content_elements", {})
    structured_data = content_analysis.get("structured_data", {})
    visual_elements = content_analysis.get("visual_elements", {})
    meta_tags = seo_metrics.get("meta_tags", {})
    meta_data = {"title": meta_tags.get("title", ""), "description": meta_tags.get("description", "")}
    if meta_data["title"] is None:
        meta_data["title"] = ""
    if meta_data["description"] is None:
        meta_data["description"] = ""

    stmt = select(SnapshotHeading).where(SnapshotHeading.snapshot_id == snapshot.id).order_by(SnapshotHeading.position)
    result = await db.execute(stmt)
    headings = result.scalars().all()

    # Format headings according to the expected schema
    formatted_headlines = [
        {"level": heading.level, "text": heading.text, "position": heading.position} for heading in headings
    ]
    tracked_page_rank = None
    if brief.analysis_metadata and "tracked_page_rank" in brief.analysis_metadata:
        tracked_page_rank = brief.analysis_metadata["tracked_page_rank"]
    if (
        not page_type
        and brief.analysis_metadata
        and "page_type" in brief.analysis_metadata
    ):
        page_type = brief.analysis_metadata.get("page_type", "")
    # Use tracked_page_rank if available, otherwise use ranking or default to "N/A"
    rank_value = tracked_page_rank if tracked_page_rank is not None else (ranking or "N/A")
    snapshot_dict = {
        "id": snapshot.id,
        "name": urlparse(snapshot.url).netloc,
        "title": meta_data["title"],
        "meta_description": meta_data["description"],
        "page_type": page_type or "",
        "url": snapshot.url,
        "key_findings": "",
        "cta_position": "",
        "faqs": "",
        "faq_count": get_nested(content_analysis, ["content_elements", "faqs", "count"], 0),
        "tables": "",
        "table_count": get_nested(content_analysis, ["content_elements", "tables", "count"], 0),
        "images": "",
        "image_count": get_nested(content_analysis, ["content_elements", "images", "count"], 0),
        "external_links": get_nested(content_analysis, ["content_elements", "links", "external_count"], 0),
        "internal_links": get_nested(content_analysis, ["content_elements", "links", "internal_count"], 0),
        "word_count": get_nested(content_analysis, ["seo_metrics", "word_count"]),
        "page_metadata": snapshot.page_metadata,
        "domestic": True,
        "number": rank_value,
        "headings": formatted_headlines,
        "last_modified": "",
        "date_created": "",
        "heading_structure": formatted_headlines,
        "ai_insights": tracked_page.ai_insights,
    }
    return snapshot_dict


async def get_competitor_questions(document_id: int, db: AsyncSession) -> list[str]:
    """Get competitor questions for a document.

    Args:
        document_id: ID of the document/brief
        db: Database session

    Returns:
        List of unique questions extracted from competitor analyses

    Raises:
        HTTPException: If document is not found or there's an error processing the request
    """
    # Ensure the document exists
    document = await get_document_by_id(document_id, db)
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Retrieve competitor data from the database
    competitors = await get_competitors_by_document(document_id, db)

    competitor_questions = [
        [
            heading.get("text", "")
            for heading in comp.get("heading_structure", [])
            if heading.get("text", "").endswith("?")
        ]
        for comp in competitors
    ]

    def normalize(s: str) -> str:
        s = s.replace("\xa0", " ")  # NBSP -> space
        s = re.sub(r"\s+", " ", s).strip()  # collapse whitespace
        return s.casefold()

    seen = set()
    deduped_questions = []
    for sublist in competitor_questions:
        for q in sublist:
            key = normalize(q)
            if key not in seen:
                seen.add(key)
                deduped_questions.append(q)

    return deduped_questions
