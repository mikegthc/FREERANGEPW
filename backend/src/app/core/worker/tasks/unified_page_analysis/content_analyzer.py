"""Content analyzer for page analysis.

This module contains the ContentAnalyzer class for analyzing page content including FAQs, visual elements, CTAs, and
structured data.
"""

import json
import re
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from typing import Any, Protocol, Union, cast
from urllib.parse import urljoin

import extruct
from bs4 import BeautifulSoup, Tag
from bs4.element import AttributeValueList, PageElement
from loguru import logger

from src.app.core.utils.common import get_nested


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
