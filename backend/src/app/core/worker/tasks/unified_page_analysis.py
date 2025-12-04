import asyncio
import json
import re
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from datetime import UTC, datetime
from typing import Any, Protocol, TypeAlias, Union, cast
from urllib.parse import urljoin, urlparse

import extruct
import lexorank
from arq.worker import Worker
from bs4 import BeautifulSoup, Tag
from bs4.element import AttributeValueList, PageElement
from langfuse import observe
from loguru import logger
from mistletoe import Document
from mistletoe.block_token import Heading, Paragraph
from mistletoe.span_token import Image
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload  # or joinedload
from thefuzz import fuzz

from src.app.core.utils.common import get_nested
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import safe_hgetall, safe_hmset, update_task_status
from src.app.core.utils.task_helpers import execute_task_with_progress, update_brief_metadata
from src.app.core.worker.db import async_session
from src.app.core.worker.utils import get_tracked_pages
from src.app.models.seo import PageContent, PageSnapshot, SnapshotHeading
from src.app.models.serp import BriefCompetitor, CompetitorHeading, CompetitorPage, CompetitorSnapshot


class HasTypeAttributes(Protocol):
    def __getattr__(self, name: str) -> Any: ...


SchemaItem = Union[Mapping[str, Any], HasTypeAttributes]


def get_base_url(url: str, html_content: str) -> str:
    """Extract base URL from the page URL or base tag."""
    soup = BeautifulSoup(html_content, "html.parser")
    base_tag = soup.find("base", href=True)
    if isinstance(base_tag, Tag):
        if href := base_tag.get("href"):
            if isinstance(href, Sequence):
                href = href[0]
            return urljoin(url, href)
    return url


class ContentAnalyzer:
    """Analyzes page content for various features."""

    SCHEMA_TYPES_OF_INTEREST = {
        "FAQPage": ["mainEntity", "mainEntityOfPage"],
        "Product": ["name", "description", "brand", "offers", "aggregateRating", "review"],
        "Article": ["headline", "author", "datePublished", "dateModified"],
        "NewsArticle": ["headline", "author", "datePublished", "dateModified"],
        "HowTo": ["step", "step[]", "steps", "supply", "tool", "totalTime"],
        "Review": ["itemReviewed", "reviewRating", "author"],
        "WebPage": ["breadcrumb", "mainEntity", "speakable"],
        "Organization": ["name", "logo", "address", "contactPoint"],
        "BreadcrumbList": ["itemListElement"],
        "LocalBusiness": ["address", "geo", "openingHours", "telephone"],
        "Service": ["serviceType", "provider", "areaServed", "hasOfferCatalog"],
    }

    def __init__(self, raw_html_content: str, cleaned_html_content: str, url: str):
        """Initialize the analyzer with HTML content and URL."""
        self.raw_soup = BeautifulSoup(raw_html_content, "html.parser")
        self.cleaned_soup = BeautifulSoup(cleaned_html_content, "html.parser")
        self.url = url
        self.raw_html_content = raw_html_content
        self.cleaned_html_content = cleaned_html_content
        self.base_url = get_base_url(url, raw_html_content)

    def analyze_faqs(self) -> dict:
        """Extract and analyze FAQ sections.

        Looks for:
        1. Schema.org FAQ markup
        2. Common FAQ HTML patterns
        3. Q&A style content

        Returns:
            dict containing FAQ analysis results
        """

        # Helper function to safely get answer text from potentially complex acceptedAnswer
        def get_answer_text(accepted_answer: list[str | dict[str, str]] | dict[str, str]) -> str:
            if isinstance(accepted_answer, dict):
                return accepted_answer.get("text", "")
            elif isinstance(accepted_answer, list) and accepted_answer:
                # Handle list of answers
                if isinstance(accepted_answer[0], dict):
                    return accepted_answer[0].get("text", "")
                else:
                    return str(accepted_answer[0])
            elif accepted_answer is not None:
                return str(accepted_answer)
            return ""

        faqs = []

        # Look for schema.org FAQ markup
        faq_schema = cast(
            Iterable[Tag], self.raw_soup.find_all("script", type="application/ld+json")
        )
        for script in faq_schema:
            if not isinstance(script, Tag) or script.string is None:
                continue
            try:
                data = json.loads(script.string)
                if isinstance(data, dict):
                    # Handle single FAQ page
                    if data.get("@type") == "FAQPage":
                        for item in data.get("mainEntity", []):
                            if not isinstance(item, dict):
                                continue

                            if item.get("@type") == "Question":
                                accepted_answer = item.get("acceptedAnswer", {})
                                faqs.append(
                                    {
                                        "question": item.get("name", ""),
                                        "answer": get_answer_text(accepted_answer),
                                        "source": "schema",
                                    }
                                )
                    # Handle array of FAQs
                    elif isinstance(data, list):
                        for item in data:
                            if not isinstance(item, dict):
                                continue

                            if item.get("@type") == "Question":
                                accepted_answer = item.get("acceptedAnswer", {})
                                faqs.append(
                                    {
                                        "question": item.get("name", ""),
                                        "answer": get_answer_text(accepted_answer),
                                        "source": "schema",
                                    }
                                )
            except json.JSONDecodeError:
                continue

        # Look for common FAQ patterns in HTML
        faq_sections = cast(
            Iterable[Tag],
            self.raw_soup.find_all(
                ["div", "section"],
                class_=lambda x: x
                and any(term in x.lower() for term in ["faq", "q&a", "questions"]),
            ),
        )

        for section in faq_sections:
            # Look for question-answer pairs
            questions = section.find_all(
                ["h2", "h3", "h4", "dt", "strong"],
                string=lambda x: x
                and ("?" in x or x.lower().startswith(("what", "how", "why", "when", "where", "who", "which"))),
            )

            for q in questions:
                # Find the closest answer after the question
                answer = q.find_next(["p", "dd", "div"])
                if answer and len(answer.get_text(strip=True)) > 20:  # Minimum answer length
                    faqs.append(
                        {"question": q.get_text(strip=True), "answer": answer.get_text(strip=True), "source": "html"}
                    )

        return {
            "count": len(faqs),
            "faqs": faqs,
            "has_schema_markup": bool(faq_schema),
            "sources": {
                "schema": len([f for f in faqs if f["source"] == "schema"]),
                "html": len([f for f in faqs if f["source"] == "html"]),
            },
        }

    def analyze_visual_elements(self) -> dict[str, Any]:
        """Analyze images, tables, and links.

        Analyzes:
        1. Images with metadata
        2. Tables with structure info
        3. Internal/external links
        4. Media elements

        Returns:
            dict containing visual elements analysis
        """
        # Image analysis
        images = [e for e in self.cleaned_soup.find_all("img") if isinstance(e, Tag)]
        image_data = [
            {
                "src": img.get("src", ""),
                "alt": img.get("alt", ""),
                "width": img.get("width", ""),
                "height": img.get("height", ""),
                "loading": img.get("loading", ""),
                "class": img.get("class", cast(AttributeValueList, [])),
                "is_lazy": bool(
                    img.get("loading") == "lazy" or "lazy" in (img.get("class", cast(AttributeValueList, [])) or [])
                ),
                "has_alt": bool(img.get("alt")),
            }
            for img in images
            if img.get("src")
        ]

        # Table analysis
        tables = [e for e in self.cleaned_soup.find_all("table") if isinstance(e, Tag)]
        table_data = []
        for table in tables:
            rows = [e for e in table.find_all("tr") if isinstance(e, Tag)]
            if rows:
                headers = []
                header_row = table.find("thead") or table.find("tr")
                if isinstance(header_row, Tag):
                    headers = [th.get_text(strip=True) for th in header_row.find_all(["th", "td"])]

                table_data.append(
                    {
                        "rows": len(rows),
                        "columns": len(rows[0].find_all(["td", "th"])) if rows else 0,
                        "has_header": bool(headers),
                        "headers": headers,
                        "has_caption": bool(table.find("caption")),
                        "is_responsive": bool(
                            "table-responsive" in (table.get("class", cast(AttributeValueList, [])) or [])
                        ),
                    }
                )

        # Link analysis
        links = cast(Iterable[Tag], self.cleaned_soup.find_all("a", href=True))
        internal_links = []
        external_links = []
        base_domain_re = re.search(r"https?://[^/]+", self.url)
        base_domain = base_domain_re.group(0) if base_domain_re else self.url

        for link in links:
            if not (href := link.get("href", "")):
                continue
            if not isinstance(href, str):
                href = href[0]
            if href.startswith(("http", "https")):
                if base_domain in href:
                    internal_links.append(
                        {
                            "url": href,
                            "text": link.get_text(strip=True),
                            "title": link.get("title", ""),
                            "has_image": bool(link.find("img")),
                        }
                    )
                else:
                    external_links.append(
                        {
                            "url": href,
                            "text": link.get_text(strip=True),
                            "title": link.get("title", ""),
                            "has_image": bool(link.find("img")),
                            "is_nofollow": "nofollow" in (link.get("rel", None) or []),
                        }
                    )
            elif href.startswith("/"):
                internal_links.append(
                    {
                        "url": f"{base_domain}{href}",
                        "text": link.get_text(strip=True),
                        "title": link.get("title", ""),
                        "has_image": bool(link.find("img")),
                    }
                )

        # Media elements
        media_elements = {
            "video": len(
                self.raw_soup.find_all(
                    ["video", 'iframe[src*="youtube"], iframe[src*="vimeo"]']
                )
            ),
            "audio": len(self.raw_soup.find_all("audio")),
            "iframe": len(self.raw_soup.find_all("iframe")),
            "svg": len(self.raw_soup.find_all("svg")),
        }

        return {
            "images": {
                "count": len(image_data),
                "details": image_data,
                "with_alt": len([img for img in image_data if img["has_alt"]]),
                "lazy_loaded": len([img for img in image_data if img["is_lazy"]]),
            },
            "tables": {
                "count": len(table_data),
                "details": table_data,
                "responsive": len([t for t in table_data if t["is_responsive"]]),
            },
            "links": {
                "internal_count": len(internal_links),
                "external_count": len(external_links),
                "internal_links": internal_links,
                "external_links": external_links,
                "nofollow_count": len([l for l in external_links if l["is_nofollow"]]),
            },
            "media": media_elements,
        }

    def find_cta_positions(self) -> list[dict]:
        """Identify and analyze CTA positions.

        Looks for:
        1. Buttons and links with CTA-like classes
        2. Form submit buttons
        3. Elements with CTA-like text

        Returns:
            list of CTAs with position and context info
        """
        cta_elements = []
        total_elements = len(self.cleaned_soup.find_all())

        # Common CTA text patterns
        cta_text_patterns = [
            r"sign[- ]?up",
            r"subscribe",
            r"register",
            r"get started",
            r"try[- ]?now",
            r"buy[- ]?now",
            r"shop[- ]?now",
            r"learn[- ]?more",
            r"contact[- ]?us",
            r"request[- ]?demo",
            r"download[- ]?now",
            r"start[- ]?free",
        ]

        # Common CTA class/id patterns
        cta_class_patterns = ["cta", "btn", "button", "action", "submit", "signup", "register", "subscribe"]

        def is_cta_text(text: str) -> bool:
            """Check if text matches CTA patterns."""
            if not text:
                return False
            text = text.lower()
            return any(re.search(pattern, text) for pattern in cta_text_patterns)

        def is_cta_class(classes: list[str]) -> bool:
            """Check if any class matches CTA patterns."""
            if not classes:
                return False
            classes_str = " ".join(classes).lower()
            return any(pattern in classes_str for pattern in cta_class_patterns)

        # Find potential CTAs
        for elem in cast(
            Iterable[Tag], self.cleaned_soup.find_all(["a", "button", "input"])
        ):
            # Skip hidden elements
            if elem.get("type") == "hidden":
                continue

            # Get element position
            previous_elements = elem.find_all_previous()
            position = len(previous_elements)

            # Get text content
            text_content = " ".join(
                filter(
                    None,
                    [
                        elem.get_text(strip=True),
                        elem.get("value", ""),
                        elem.get("title", ""),
                        elem.get("aria-label", ""),
                    ],
                )
            )

            # Check if element is likely a CTA
            classes = elem.get("class", [])
            is_cta = (
                is_cta_text(text_content)
                or is_cta_class(classes)
                or elem.get("type") in ["submit", "button"]
                or "btn" in (elem.get("class", []) or [])
            )

            if is_cta and text_content:
                # Get parent context
                parent = elem.find_parent(["div", "section", "form"])
                parent_classes = parent.get("class", []) if parent else []

                cta_elements.append(
                    {
                        "type": elem.name,
                        "position": position,
                        "relative_position": f"{(position / total_elements) * 100:.2f}%",
                        "text": text_content,
                        "classes": classes,
                        "parent_classes": parent_classes,
                        "is_button": elem.name == "button" or "btn" in classes,
                        "is_form_submit": elem.get("type") == "submit",
                        "section": self._get_section_name(elem),
                        "attributes": {
                            "href": elem.get("href"),
                            "type": elem.get("type"),
                            "id": elem.get("id"),
                            "name": elem.get("name"),
                        },
                    }
                )

        return sorted(cta_elements, key=lambda x: x["position"])

    def _get_section_name(self, elem: PageElement) -> str:
        """Get the name/identifier of the section containing the element."""
        for parent in elem.parents:
            # Check for section identifiers
            if parent.get("id"):
                return f"#{parent['id']}"
            if parent.get("class"):
                return f".{' .'.join(parent['class'])}"
            if parent.name in ["section", "article", "main", "header", "footer"]:
                return parent.name
        return "unknown"

    def analyze_structured_data(self) -> dict[str, Any]:
        """Extract and analyze all structured data from the page. Includes JSON-LD, Microdata, RDFa, and Open
        Graph.

        Returns:
            dict containing structured data analysis results
        """
        try:
            # Extract all structured data using extruct
            data = {}
            try:
                # First try using the high-level extract function
                data = extruct.extract(
                    self.raw_html_content,
                    base_url=self.base_url,
                    syntaxes=["json-ld", "microdata", "rdfa", "opengraph"],
                    uniform=True,
                )
            except json.JSONDecodeError as json_err:
                logger.warning(f"JSON decode error in extruct: {str(json_err)}. Trying fallback extraction.")
                # Fallback with simplified extraction for JSON-LD
                try:
                    from extruct.jsonld import JsonLdExtractor

                    json_ld_extractor = JsonLdExtractor()
                    json_ld_data = json_ld_extractor.extract(self.raw_html_content)

                    # If this worked, add it to our data structure
                    if json_ld_data:
                        data = {"json-ld": json_ld_data, "microdata": [], "rdfa": [], "opengraph": []}
                except Exception:
                    # Manual extraction as a last resort
                    json_ld_data = []
                    json_ld_scripts = cast(
                        Iterable[Tag],
                        self.raw_soup.find_all("script", type="application/ld+json"),
                    )

                    for script in json_ld_scripts:
                        try:
                            if script.string:
                                json_str = script.string.strip()
                                # Try to fix common JSON syntax errors
                                json_str = re.sub(r",\s*([\]}])", r"\1", json_str)
                                json_data = json.loads(json_str)
                                if isinstance(json_data, dict):
                                    json_ld_data.append(json_data)
                                elif isinstance(json_data, list):
                                    json_ld_data.extend(json_data)
                        except Exception:
                            continue

                    # Add the manually extracted JSON-LD data
                    data = {"json-ld": json_ld_data, "microdata": [], "rdfa": [], "opengraph": []}

            # Ensure data is a dictionary
            if not isinstance(data, dict):
                data = {}

            # Initialize results structure
            results = {
                "schemas_found": [],
                "by_type": {},
                "counts": {
                    "json_ld": len(get_nested(data, ["json-ld"], [])),
                    "microdata": len(get_nested(data, ["microdata"], [])),
                    "rdfa": len(get_nested(data, ["rdfa"], [])),
                    "opengraph": len(get_nested(data, ["opengraph"], [])),
                },
                "summary": {"total_schemas": 0, "schema_types": [], "implementation_counts": {}},
            }

            def empty_schema_list() -> list[SchemaItem | None]:
                """Return an empty list with the correct type hint."""
                return []

            # Process JSON-LD
            for item in get_nested(data, ["json-ld"], empty_schema_list()):
                if not item:
                    continue
                self._process_schema_item(item, "json-ld", results)

            # Process Microdata
            for item in get_nested(data, ["microdata"], empty_schema_list()):
                if not item:
                    continue
                self._process_schema_item(item, "microdata", results)

            # Process RDFa
            for item in get_nested(data, ["rdfa"], empty_schema_list()):
                if not item:
                    continue
                self._process_schema_item(item, "rdfa", results)

            # Process Open Graph tags
            og_dict = {}
            og_meta_tags = cast(
                Iterable[Tag],
                self.raw_soup.find_all(
                    "meta", property=lambda x: x and x.startswith("og:")
                ),
            )
            if og_meta_tags:
                for tag in og_meta_tags:
                    prop = tag.get("property", "")
                    content = tag.get("content", "")
                    if prop and content:
                        og_dict[prop] = content

            # Add to by_type for consistent access
            if og_dict:
                results["by_type"]["opengraph"] = og_dict

                # Also add 'website' to schemas_found if we have OpenGraph data
                if (
                    "og:type" in og_dict
                    and og_dict["og:type"] == "website"
                    and "website" not in results["schemas_found"]
                ):
                    results["schemas_found"].append("website")

            # Add summary statistics
            results["summary"] = {
                "total_schemas": len(results["schemas_found"]),
                "schema_types": results["schemas_found"],
                "implementation_counts": {
                    schema_type: len(instances) if isinstance(instances, list) else 1
                    for schema_type, instances in results["by_type"].items()
                },
            }

            return results

        except Exception as e:
            logger.error(f"Error extracting structured data: {str(e)}")
            return {
                "error": str(e),
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
                "summary": {"total_schemas": 0, "schema_types": [], "implementation_counts": {}},
            }

    def _process_schema_item(self, item: SchemaItem, source_type: str, results: MutableMapping[str, Any]) -> None:
        """Helper method to process a schema item and add it to results."""
        if not isinstance(item, dict):
            # Try to get schema type from non-dictionary item if possible
            schema_type = None
            if hasattr(item, "@type"):
                schema_type = getattr(item, "@type")
            elif hasattr(item, "type"):
                schema_type = getattr(item, "type")

            if not schema_type:
                return
        else:
            # Get schema type based on source type
            if source_type == "json-ld":
                schema_type = item.get("@type")
            else:
                schema_type = item.get("type")

            if not schema_type:
                return

        # Handle both string and list schema types
        if isinstance(schema_type, list):
            schema_types = schema_type
        else:
            schema_types = [schema_type]

        for st in schema_types:
            if st not in results["schemas_found"]:
                results["schemas_found"].append(st)

            if st in self.SCHEMA_TYPES_OF_INTEREST:
                if st not in results["by_type"]:
                    results["by_type"][st] = []

                # Extract properties of interest
                properties = {}
                for prop in self.SCHEMA_TYPES_OF_INTEREST[st]:
                    if isinstance(item, dict) and prop in item:
                        properties[prop] = item[prop]
                    elif hasattr(item, prop):
                        properties[prop] = getattr(item, prop)

                results["by_type"][st].append({"source": source_type, "properties": properties})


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


@observe(name="process_unified_content_analysis_for_graph", as_type="span")
async def process_unified_content_analysis_for_graph(
    *args: dict[str, Any] | int, **kwargs: Redis | int | bool
) -> dict[str, Any]:
    """Process content analysis as part of the graph-based brief processing. Handles both tracked pages and
    competitor pages in a unified way.

    The function expects:
    - redis: Redis client instance
    - document_id: ID of the document to process
    - force: (Optional) If True, force reprocessing even if already completed

    These can be provided as positional arguments (redis, document_id, force),
    keyword arguments, or inside a context dictionary.

    Args:
        *args: Variable positional arguments
        **kwargs: Variable keyword arguments

    Returns:
        dict[str, Any]: Results of content analysis processing
    """
    try:
        # Log the invocation
        logger.info(f"Unified content analysis invoked with {len(args)} args and {len(kwargs)} kwargs")

        # Initialize variables
        redis = None
        document_id = None
        force = False

        # Simple extraction from kwargs first (most explicit)
        if "redis" in kwargs and isinstance(kwargs["redis"], Redis):
            redis = kwargs["redis"]
            logger.info("Found Redis in kwargs")

        if "document_id" in kwargs:
            document_id = kwargs["document_id"]
            logger.info(f"Found document_id in kwargs: {document_id}")

        if "force" in kwargs and isinstance(kwargs["force"], bool):
            force = kwargs["force"]
            logger.info(f"Found force in kwargs: {force}")

        # Handle standard positional args pattern (redis, document_id, force)
        if len(args) >= 2 and redis is None and document_id is None:
            if isinstance(args[0], Redis) and isinstance(args[1], int):
                redis = args[0]
                document_id = args[1]
                logger.info(f"Using standard positional args pattern (redis, document_id): {document_id}")

                # Check for force parameter
                if len(args) >= 3 and isinstance(args[2], bool):
                    force = args[2]
                    logger.info(f"Found force in positional args: {force}")

        # Check for context dict pattern
        for arg in args:
            if isinstance(arg, dict):
                # Try to find redis
                if redis is None and "redis" in arg:
                    redis = arg["redis"]
                    logger.info("Found Redis in context dict")

                # Try to find document_id
                if document_id is None and "document_id" in arg:
                    document_id = arg["document_id"]
                    logger.info(f"Found document_id in context dict: {document_id}")

                # Try to find force
                if "force" in arg:
                    force = arg["force"]
                    logger.info(f"Found force in context dict: {force}")

        # Check for int arg (assume it's document_id)
        if document_id is None:
            for arg in args:
                if isinstance(arg, int):
                    document_id = arg
                    logger.info(f"Found document_id as integer arg: {document_id}")
                    break

        # Validate we have the necessary parameters
        if document_id is None or not isinstance(document_id, int):
            raise ValueError("Missing or invalid document_id parameter")

        # Get Redis client if not provided
        if redis is None:
            logger.info("Redis client not provided, creating a new one")
            from src.app.core.redis_pool import get_redis_client_from_config

            redis = await get_redis_client_from_config()

        # Execute the content analysis task with progress tracking
        # Generic wrapper - determine document type and route accordingly
        from src.app.core.worker.tasks.document_tasks_generic import get_document_context
        from src.app.models.enums import DocumentType

        try:
            doc_context = await get_document_context(document_id)
            doc_type = doc_context["document_type"]
            logger.info(f"Processing content analysis for {doc_type.value} document {document_id}")
        except Exception as e:
            logger.error(f"Failed to get document context for {document_id}: {e}")
            return {"status": "error", "message": f"Document {document_id} not found or invalid"}

        if doc_type in (DocumentType.BRIEF, DocumentType.COMPETITOR_ANALYSIS):
            # For Brief documents, use the original implementation
            logger.info(f"Calling analyze_content_for_brief with document_id={document_id}, force={force}")
            return await execute_task_with_progress(
                redis=redis,
                task_key=f"task:document_{document_id}:content_analysis",
                task_name="content_analysis",
                document_id=document_id,
                task_function=analyze_content_for_brief,
                function_args=[
                    document_id,
                    redis,
                    force,
                ],  # Pass force parameter to the task function
                timeout=1800,  # 30 minutes timeout
                should_update_metadata=False,
            )

        elif doc_type in (DocumentType.KEYWORD_ANALYSIS):
            # For keyword analysis documents, content analysis is not applicable (no tracked/competitor pages to analyze)
            logger.info(f"Content analysis not applicable for {doc_type.value} {document_id}")
            return {"status": "skipped", "message": f"Content analysis not applicable for {doc_type.value}"}

        else:
            return {"status": "error", "message": f"Unsupported document type: {doc_type}"}

    except Exception as e:
        logger.error(f"Error in process_unified_content_analysis_for_graph: {str(e)}", exc_info=True)
        return {"status": "error", "message": str(e)}


async def analyze_content_for_brief(document_id: int, redis: Redis | None = None, force: bool = False) -> dict[str, Any]:
    """Analyze content for both tracked pages and competitor pages.

    Args:
        document_id: ID of the brief to analyze
        redis: Optional Redis client for status updates
        force: If True, force reprocessing even if already completed

    Returns:
        dict[str, Any]: Results of content analysis
    """
    logger.info(f"Analyzing content for brief {document_id}")

    # If redis client wasn't provided, get one
    if redis is None:
        logger.info("Redis client not provided, creating a new one")
        from src.app.core.redis_pool import get_redis_client_from_config

        try:
            redis = await get_redis_client_from_config()
        except Exception as e:
            logger.error(f"Failed to create Redis client: {str(e)}")
            # Continue without Redis - status updates will fail but content analysis can proceed
    assert redis is not None, "Redis client must be provided or created"

    try:
        # Get tracked pages
        tracked_pages = await get_tracked_pages(document_id)

        # Get competitor pages
        async with optimized_transaction_pattern() as session:
            # Using a short transaction for query only
            async with session.begin():
                # Get all competitor pages for the brief
                stmt_cp = (
                    select(CompetitorPage)
                    .join(BriefCompetitor, BriefCompetitor.competitor_page_id == CompetitorPage.id)
                    .where(BriefCompetitor.document_id == document_id, CompetitorPage.is_deleted == False)
                )
                result_cp = await session.execute(stmt_cp)
                competitor_pages = result_cp.scalars().all()

        logger.info(
            f"Found {len(tracked_pages)} tracked pages and {len(competitor_pages)} competitor pages for brief {document_id}"
        )

        # Calculate total pages for progress tracking
        total_pages = len(tracked_pages) + len(competitor_pages)
        processed_pages = 0

        # Update status for progress tracking
        status_key = f"task:document_{document_id}:content_analysis"
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="running",
            progress=0,
            task_name="content_analysis",
            metadata={"total_pages": total_pages, "processed_pages": 0, "started_at": datetime.now(UTC).isoformat()},
        )

        # Process all tracked pages
        tracked_results = {}
        for i, page in enumerate(tracked_pages):
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt_ps = (
                            select(PageSnapshot)
                            .where(PageSnapshot.tracked_page_id == page.id, PageSnapshot.is_deleted == False)
                            .order_by(PageSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result_ps = await session.execute(stmt_ps)
                        snapshot = result_ps.scalar_one_or_none()

                        if not snapshot or not snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for tracked page {page.id}")
                            continue

                    # Create a minimal context for analyze_snapshot
                    ctx = {"redis": redis, "document_id": document_id}

                    # Use the unified analyze_snapshot function
                    result = await analyze_snapshot(ctx, snapshot.id)

                    # Extract title and analysis summary from snapshot content_analysis
                    if hasattr(snapshot, "content_analysis") and snapshot.content_analysis:
                        analysis_results = snapshot.content_analysis

                        # Add to results
                        tracked_results[page.id] = {
                            "url": page.main_url,
                            "snapshot_id": snapshot.id,
                            "title": get_nested(analysis_results, ["seo_metrics", "meta_tags", "title"], ""),
                            "analysis_summary": {
                                "word_count": get_nested(analysis_results, ["seo_metrics", "word_count"], 0),
                                "schemas_found": get_nested(analysis_results, ["structured_data", "schemas_found"], []),
                                "faqs_count": analysis_results.get("content_elements", {})
                                .get("faqs", {})
                                .get("count", 0),
                                "image_count": analysis_results.get("content_elements", {})
                                .get("images", {})
                                .get("count", 0),
                            },
                        }
                    else:
                        tracked_results[page.id] = {
                            "url": page.main_url,
                            "snapshot_id": snapshot.id,
                            "title": "",
                            "analysis_summary": {
                                "word_count": 0,
                                "schemas_found": [],
                                "faqs_count": 0,
                                "image_count": 0,
                            },
                        }

                    # Generate page content from markdown
                    await generate_page_content(snapshot.id)

                    # Update progress
                    processed_pages += 1
                    progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0

                    # Update task status with progress
                    await update_task_status(
                        redis=redis,
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="content_analysis",
                        metadata={
                            "total_pages": total_pages,
                            "processed_pages": processed_pages,
                            "current_page": f"tracked_page:{page.id}",
                            "page_url": page.main_url,
                        },
                    )

                    logger.info(
                        f"Successfully analyzed tracked page {page.id}: {page.main_url} ({processed_pages}/{total_pages})"
                    )
            except Exception as e:
                logger.error(f"Error analyzing tracked page {page.id}: {str(e)}")

        # Process competitor pages
        competitor_results = {}
        for c_page in competitor_pages:
            try:
                # Get latest snapshot
                async with optimized_transaction_pattern() as session:
                    async with session.begin():
                        stmt_cs = (
                            select(CompetitorSnapshot)
                            .where(
                                CompetitorSnapshot.competitor_page_id == c_page.id,
                                CompetitorSnapshot.is_deleted == False,
                            )
                            .order_by(CompetitorSnapshot.created_at.desc())
                            .limit(1)
                        )
                        result_cs = await session.execute(stmt_cs)
                        c_snapshot = result_cs.scalar_one_or_none()

                        if not c_snapshot or not c_snapshot.raw_html:
                            logger.warning(f"No valid snapshot found for competitor page {c_page.id}")
                            continue

                    # Create a minimal context for analyze_snapshot
                    ctx = {"redis": redis, "document_id": document_id}

                    # Use the unified analyze_snapshot function
                    result = await analyze_snapshot(ctx, c_snapshot.id)

                    # Extract data from snapshot content_analysis
                    if hasattr(c_snapshot, "content_analysis") and c_snapshot.content_analysis:
                        analysis_results = c_snapshot.content_analysis

                        competitor_results[c_page.id] = {
                            "url": c_page.url,
                            "snapshot_id": c_snapshot.id,
                            "domain": urlparse(c_page.url).netloc,
                            "title": get_nested(analysis_results, ["seo_metrics", "meta_tags", "title"], ""),
                            "analysis_summary": {
                                "word_count": get_nested(analysis_results, ["seo_metrics", "word_count"], 0),
                                "schemas_found": get_nested(analysis_results, ["structured_data", "schemas_found"], []),
                                "faqs_count": analysis_results.get("content_elements", {})
                                .get("faqs", {})
                                .get("count", 0),
                                "image_count": analysis_results.get("content_elements", {})
                                .get("images", {})
                                .get("count", 0),
                            },
                        }
                    else:
                        competitor_results[page.id] = {
                            "url": c_page.url,
                            "snapshot_id": c_snapshot.id,
                            "domain": urlparse(c_page.url).netloc,
                            "title": "",
                            "analysis_summary": {
                                "word_count": 0,
                                "schemas_found": [],
                                "faqs_count": 0,
                                "image_count": 0,
                            },
                        }

                    # Update progress
                    processed_pages += 1
                    progress = int((processed_pages / total_pages) * 100) if total_pages > 0 else 0

                    # Update task status with progress
                    await update_task_status(
                        redis=redis,
                        task_key=status_key,
                        status="running",
                        progress=progress,
                        task_name="content_analysis",
                        metadata={
                            "total_pages": total_pages,
                            "processed_pages": processed_pages,
                            "current_page": f"competitor_page:{c_page.id}",
                            "page_url": c_page.url,
                        },
                    )

                    logger.info(
                        f"Successfully analyzed competitor page {c_page.id}: {c_page.url} ({processed_pages}/{total_pages})"
                    )
            except Exception as e:
                logger.error(f"Error analyzing competitor page {c_page.id}: {str(e)}")

        # Update brief metadata with analysis results
        await update_brief_metadata(
            document_id=document_id,
            metadata={
                "content_analysis_results": {
                    "tracked_pages_analyzed": len(tracked_results),
                    "competitor_pages_analyzed": len(competitor_results),
                    "completed_at": datetime.now(UTC).isoformat(),
                },
                "tasks": {"content_analysis": {"completed": True, "completed_at": datetime.now(UTC).isoformat()}},
            },
        )

        # Final status update
        await update_task_status(
            redis=redis,
            task_key=status_key,
            status="completed",
            progress=100,
            task_name="content_analysis",
            metadata={
                "total_pages": total_pages,
                "processed_pages": processed_pages,
                "completed_at": datetime.now(UTC).isoformat(),
                "tracked_pages_analyzed": len(tracked_results),
                "competitor_pages_analyzed": len(competitor_results),
                "completed": True,  # Add this field for frontend compatibility
            },
        )

        # Also update the task chain key that the frontend is polling
        task_chain_key = f"document:{document_id}:task_chain"
        try:
            # Get existing tasks data
            task_data = await safe_hgetall(redis, task_chain_key, {})

            # Get tasks JSON if it exists
            tasks_str = task_data.get("tasks", "{}")
            tasks = {}

            try:
                if isinstance(tasks_str, bytes):
                    tasks_str = tasks_str.decode("utf-8")
                tasks = json.loads(tasks_str)
            except (json.JSONDecodeError, TypeError):
                tasks = {}

            # Update the content_analysis task
            now = datetime.now(UTC).isoformat()
            tasks["content_analysis"] = {
                "completed": True,
                "started_at": get_nested(tasks, ["content_analysis", "started_at"], now),
                "completed_at": now,
            }

            # Update the task chain
            await safe_hmset(
                redis=redis,
                key=task_chain_key,
                mapping={
                    "tasks": json.dumps(tasks),
                    "updated_at": now,
                    "progress": "100",  # Make sure progress is updated too
                },
                expire_seconds=86400,  # 24 hours TTL
            )

            logger.info(f"Updated task chain status for content_analysis in brief {document_id}")
        except Exception as e:
            logger.error(f"Error updating task chain status: {str(e)}")
            # Continue despite this error - the main task has completed successfully

        # Create a simplified version to avoid serialization issues
        simplified_results = {
            "status": "completed",
            "tracked_pages_analyzed": len(tracked_results),
            "competitor_pages_analyzed": len(competitor_results),
            "tracked_urls": [data.get("url", "") for data in tracked_results.values()],
            "competitor_urls": [data.get("url", "") for data in competitor_results.values()],
            "completion_time": datetime.now(UTC).isoformat(),
        }

        # Return minimal data to prevent serialization issues
        return simplified_results

    except Exception as e:
        logger.error(f"Error in content analysis for brief {document_id}: {str(e)}")

        # Update task status to failed
        try:
            status_key = f"task:document_{document_id}:content_analysis"
            await update_task_status(
                redis=redis, task_key=status_key, status="failed", task_name="content_analysis", error=str(e)
            )
        except Exception as status_error:
            logger.error(f"Failed to update error status: {str(status_error)}")

        raise


async def analyze_page_content(
    html_content: str,
    cleaned_html_content: str,
    url: str,
    snapshot_id: int,
    page_type: str = "tracked_page",
) -> dict[str, Any]:
    """Analyze page content and extract structured information.

    Args:
        html_content: HTML content to analyze
        url: URL of the page
        snapshot_id: ID of the snapshot
        page_type: Type of page ('tracked_page' or 'competitor_page')

    Returns:
        dict[str, Any]: Content analysis results
    """
    logger.info(f"Analyzing content for {page_type} snapshot {snapshot_id}")

    try:
        # Create analyzer instance
        analyzer = ContentAnalyzer(html_content, cleaned_html_content, url)

        # Run analyses with timeouts to prevent hanging on malformed content
        try:
            structured_data = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_structured_data),
                timeout=60.0,  # 60 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing structured data: {str(e)}")
            structured_data = {
                "schemas_found": [],
                "by_type": {},
                "counts": {"json_ld": 0, "microdata": 0, "rdfa": 0, "opengraph": 0},
                "summary": {"total_schemas": 0, "schema_types": [], "implementation_counts": {}},
            }

        try:
            visual_elements = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_visual_elements),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing visual elements: {str(e)}")
            visual_elements = {
                "images": {"count": 0, "details": [], "with_alt": 0, "lazy_loaded": 0},
                "tables": {"count": 0, "details": [], "responsive": 0},
                "links": {
                    "internal_count": 0,
                    "external_count": 0,
                    "internal_links": [],
                    "external_links": [],
                    "nofollow_count": 0,
                },
                "media": {"video": 0, "audio": 0, "iframe": 0, "svg": 0},
            }

        try:
            cta_positions = await asyncio.wait_for(
                asyncio.to_thread(analyzer.find_cta_positions),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout finding CTA positions: {str(e)}")
            cta_positions = []

        try:
            faq_analysis = await asyncio.wait_for(
                asyncio.to_thread(analyzer.analyze_faqs),
                timeout=30.0,  # 30 second timeout
            )
        except (TimeoutError, Exception) as e:
            logger.warning(f"Error or timeout analyzing FAQs: {str(e)}")
            faq_analysis = {"count": 0, "faqs": [], "has_schema_markup": False, "sources": {"schema": 0, "html": 0}}

        # Calculate word count and text/HTML ratio
        text_content = analyzer.cleaned_soup.get_text(strip=True)
        word_count = len(text_content.split())
        text_html_ratio = (
            len(text_content) / len(cleaned_html_content)
            if cleaned_html_content
            else None
        )

        # Count headings
        heading_counts = {
            f"h{i}_count": len(analyzer.cleaned_soup.find_all(f"h{i}"))
            for i in range(1, 7)
        }

        # Extract meta tags
        meta_description = analyzer.raw_soup.find("meta", {"name": "description"})
        meta_robots = analyzer.raw_soup.find("meta", {"name": "robots"})
        canonical_url = analyzer.raw_soup.find("link", {"rel": "canonical"})
        meta_tags = {
            "title": (
                analyzer.raw_soup.title.string if analyzer.raw_soup.title else None
            ),
            "description": (
                meta_description["content"]
                if isinstance(meta_description, Tag)
                else None
            ),
            "robots": (
                meta_robots["content"] if isinstance(meta_robots, Tag) else None
            ),
            "canonical": (
                canonical_url["href"] if isinstance(canonical_url, Tag) else None
            ),
        }

        # Count resources
        resource_counts = {
            "scripts": len(analyzer.raw_soup.find_all("script")),
            "stylesheets": len(
                analyzer.raw_soup.find_all("link", {"rel": "stylesheet"})
            ),
            "images": len(analyzer.cleaned_soup.find_all("img")),
            "fonts": len(
                analyzer.raw_soup.find_all(
                    "link", {"rel": ["preload", "stylesheet"], "as": "font"}
                )
            ),
        }

        # Store all analysis data in the structured format
        analysis_data = {
            "version": "1.0",
            "analyzed_at": datetime.now(UTC).isoformat(),
            "structured_data": {
                "schemas_found": structured_data["schemas_found"],
                "by_type": structured_data["by_type"],
                "counts": structured_data["counts"],
                "summary": structured_data["summary"],
            },
            "content_elements": {
                "faqs": {
                    "count": faq_analysis["count"],
                    "items": faq_analysis["faqs"],
                    "has_schema_markup": faq_analysis["has_schema_markup"],
                },
                "images": {
                    "count": visual_elements["images"]["count"],
                    "with_alt": visual_elements["images"]["with_alt"],
                    "details": visual_elements["images"]["details"],
                },
                "tables": {
                    "count": visual_elements["tables"]["count"],
                    "with_headers": len([t for t in visual_elements["tables"]["details"] if t["has_header"]]),
                    "details": visual_elements["tables"]["details"],
                },
                "links": {
                    "internal_count": visual_elements["links"]["internal_count"],
                    "external_count": visual_elements["links"]["external_count"],
                    "internal_links": visual_elements["links"]["internal_links"],
                    "external_links": visual_elements["links"]["external_links"],
                },
                "ctas": {"count": len(cta_positions), "items": cta_positions},
            },
            "seo_metrics": {
                "text_html_ratio": text_html_ratio,
                "word_count": word_count,
                "heading_structure": heading_counts,
                "meta_tags": meta_tags,
            },
            "performance_metrics": {"page_size": len(html_content), "resource_counts": resource_counts},
        }

        return analysis_data

    except Exception as e:
        logger.error(f"Error analyzing content for {page_type} snapshot {snapshot_id}: {str(e)}")
        # Return basic error analysis
        return {"version": "1.0", "analyzed_at": datetime.now(UTC).isoformat(), "error": str(e), "status": "failed"}


async def analyze_snapshot(ctx: Worker | dict[str, Any], snapshot_id: int) -> str:
    """Analyze page snapshot content and extract headings in a single operation. Works with both PageSnapshot and
    CompetitorSnapshot.

    This unified function combines:
    1. Page content analysis (schema, links, images, etc.)
    2. Heading extraction and storage

    Args:
        ctx: Worker context or context dictionary
        snapshot_id: ID of the snapshot to analyze

    Returns:
        str: Success message
    """
    logger.info(f"Starting unified content analysis [snapshot_id={snapshot_id}]")

    # Initialize variables we'll need
    raw_html = None
    cleaned_html = None
    url = None
    is_competitor = False
    snapshot_type = None
    analysis_results = None
    headings_data = []
    soup = None

    # Step 1: Fetch the snapshot and extract necessary data
    # Use a single function call with one session to get everything we need
    try:
        fetch_result = await fetch_snapshot_data(snapshot_id)
        if isinstance(fetch_result, str):
            # Error message was returned
            return fetch_result

        # Extract the returned data
        raw_html = fetch_result["raw_html"]
        cleaned_html = fetch_result["cleaned_html"]
        url = fetch_result["url"]
        is_competitor = fetch_result["is_competitor"]
        snapshot_type = "competitor_page" if is_competitor else "tracked_page"

    except Exception as e:
        logger.error(f"Failed to fetch snapshot data: {str(e)}", exc_info=True)
        return f"Error fetching snapshot data: {str(e)}"

    # Step 2: Analyze content without any session
    try:
        # Analyze content
        analysis_results = await analyze_page_content(
            raw_html, cleaned_html, url, snapshot_id, snapshot_type
        )

        # Parse HTML for headings
        if is_competitor:
            logger.info(f"Extracting headings for competitor snapshot {snapshot_id}")
            soup = BeautifulSoup(raw_html, "html.parser")
        else:
            logger.info(f"Extracting headings for tracked snapshot {snapshot_id}")
            soup = BeautifulSoup(cleaned_html, "html.parser")

        position = 0
        for tag in cast(
            Iterable[Tag], soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        ):
            # Skip empty headings
            text = tag.get_text(strip=True)
            if not text:
                continue

            # Get heading level from tag name
            level = int(tag.name[1])

            # Store heading data
            headings_data.append(
                {
                    "level": level,
                    "text": text[:255],  # Truncate to fit in String column
                    "position": position,
                }
            )
            position += 1
    except Exception as e:
        logger.error(f"Failed to analyze content: {str(e)}", exc_info=True)
        return f"Error analyzing content: {str(e)}"

    # Step 3: Update the database with our analysis results
    try:
        # Capture the results of the update operation
        update_result = await update_snapshot_with_analysis(snapshot_id, is_competitor, analysis_results, headings_data)
        if isinstance(update_result, str) and update_result.startswith("Error"):
            return update_result
    except Exception as e:
        logger.error(f"Failed to update snapshot with analysis: {str(e)}", exc_info=True)
        # Try to set the error status
        await mark_snapshot_analysis_failed(snapshot_id, is_competitor, str(e))
        return f"Error updating snapshot with analysis: {str(e)}"

    # Step 4: Log analysis results summary
    try:
        # Only log if analysis was successful
        page_type = "competitor" if is_competitor else "tracked"
        logger.info(f"Successfully analyzed {page_type} snapshot {snapshot_id}")
        logger.info(f"Content Analysis Summary for {url}:")
        logger.info(f"- Word Count: {get_nested(analysis_results, ['seo_metrics', 'word_count'], 0)}")
        logger.info(f"- Headings: {len(headings_data)}")

        image_count = get_nested(analysis_results, ["content_elements", "images", "count"], 0)
        with_alt = get_nested(analysis_results, ["content_elements", "images", "with_alt"], 0)
        logger.info(f"- Images: {image_count} ({with_alt} with alt text)")

        internal = get_nested(analysis_results, ["content_elements", "links", "internal_count"], 0)
        external = get_nested(analysis_results, ["content_elements", "links", "external_count"], 0)
        logger.info(f"- Links: {internal} internal, {external} external")

        faq_count = get_nested(analysis_results, ["content_elements", "faqs", "count"], 0)
        logger.info(f"- FAQs: {faq_count}")

        cta_count = get_nested(analysis_results, ["content_elements", "ctas", "count"], 0)
        logger.info(f"- CTAs: {cta_count}")

        schemas: list[str] = get_nested(analysis_results, ["structured_data", "schemas_found"], [])
        logger.info(f"- Schema.org types: {', '.join(schemas) or 'None'}")
    except Exception as e:
        # Logging errors shouldn't affect the overall success
        logger.error(f"Error logging analysis results: {str(e)}")

    # Return success
    return f"Successfully analyzed {page_type} page snapshot {snapshot_id} with {len(headings_data)} headings"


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
