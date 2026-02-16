"""Mock FirecrawlService with realistic scraped content responses.

This module provides a mock implementation of FirecrawlService that returns realistic web page content for testing
without making actual API calls.
"""

import random
from typing import Any
from unittest.mock import MagicMock
from urllib.parse import urlparse


class MockFirecrawlService:
    """Mock implementation of FirecrawlService with realistic scraped content.

    This mock provides realistic HTML and markdown content that simulates
    what would be returned from scraping actual web pages.

    Usage:
        mock_service = MockFirecrawlService()
        result = await mock_service.scrape_url("https://example.com/page")
    """

    # Sample headings for generated content
    SAMPLE_HEADINGS = [
        "Introduction",
        "What You Need to Know",
        "Key Benefits",
        "How It Works",
        "Getting Started",
        "Best Practices",
        "Common Questions",
        "Expert Tips",
        "Conclusion",
        "Related Topics",
    ]

    # Sample paragraphs for generated content
    SAMPLE_PARAGRAPHS = [
        "Understanding the fundamentals is crucial for making informed decisions. This comprehensive guide covers everything you need to know about the topic.",
        "Our experts have analyzed the latest trends and compiled the most important information to help you succeed.",
        "Whether you're a beginner or an experienced professional, these insights will help you optimize your approach.",
        "Research shows that following these best practices can significantly improve your results.",
        "Many people overlook these important factors, but they can make a substantial difference in outcomes.",
        "The key to success lies in understanding the underlying principles and applying them consistently.",
        "We've gathered insights from industry leaders to bring you the most up-to-date information available.",
        "This step-by-step approach has helped thousands of people achieve their goals.",
    ]

    def __init__(self, mock: bool = True):
        """Initialize mock Firecrawl service.

        Args:
            mock: Always True for mock service
        """
        self.mock = True
        self.client = MagicMock()

    async def scrape_url(
        self,
        url: str,
        origin_country: str | None = None,
        language: str | None = None,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock scraped content for a URL.

        Args:
            url: URL to scrape
            origin_country: Country code for geo-located scraping
            language: Language code for content
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing scraped content and metadata
        """
        parsed_url = urlparse(url)
        domain = parsed_url.netloc
        path = parsed_url.path.strip("/") or "home"

        # Generate title from URL path
        title = self._generate_title_from_path(path)

        # Generate markdown content
        markdown = self._generate_markdown_content(title)

        # Generate HTML content
        html = self._generate_html_content(title, markdown)

        return {
            "success": True,
            "data": {
                "markdown": markdown,
                "html": html,
                "rawHtml": html,
                "metadata": {
                    "title": title,
                    "description": f"Comprehensive guide to {title.lower()}. Learn everything you need to know.",
                    "language": language or "en",
                    "sourceURL": url,
                    "statusCode": 200,
                    "og:title": title,
                    "og:description": f"Expert insights on {title.lower()}",
                    "og:type": "article",
                },
                "links": [
                    f"{url}/related-topic-1",
                    f"{url}/related-topic-2",
                    f"{url}/related-topic-3",
                ],
                "actions": {
                    "screenshots": [],
                },
            },
            "url": url,
            "domain": domain,
        }

    async def scrape_urls(
        self,
        urls: list[str],
        origin_country: str | None = None,
        language: str | None = None,
        **kwargs,
    ) -> list[dict[str, Any]]:
        """Return mock scraped content for multiple URLs.

        Args:
            urls: List of URLs to scrape
            origin_country: Country code for geo-located scraping
            language: Language code for content
            **kwargs: Additional parameters (ignored)

        Returns:
            List of dicts containing scraped content and metadata
        """
        results = []
        for url in urls:
            result = await self.scrape_url(url, origin_country, language, **kwargs)
            results.append(result)
        return results

    def _generate_title_from_path(self, path: str) -> str:
        """Generate a page title from URL path."""
        # Convert path to title case and replace dashes/underscores
        words = path.replace("-", " ").replace("_", " ").split("/")
        title_parts = [word.title() for word in words if word]
        if title_parts:
            return " - ".join(title_parts[:2])  # Max 2 parts
        return "Home Page"

    def _generate_markdown_content(self, title: str) -> str:
        """Generate realistic markdown content."""
        headings = random.sample(self.SAMPLE_HEADINGS, min(5, len(self.SAMPLE_HEADINGS)))
        paragraphs = random.sample(self.SAMPLE_PARAGRAPHS, min(6, len(self.SAMPLE_PARAGRAPHS)))

        content_parts = [f"# {title}\n"]

        for i, heading in enumerate(headings):
            content_parts.append(f"\n## {heading}\n")
            if i < len(paragraphs):
                content_parts.append(f"\n{paragraphs[i]}\n")

            # Add a list to some sections
            if random.random() > 0.5:
                content_parts.append("\n")
                for j in range(random.randint(3, 5)):
                    content_parts.append(f"- Point {j + 1} about {heading.lower()}\n")

        # Add a FAQ section sometimes
        if random.random() > 0.5:
            content_parts.append("\n## Frequently Asked Questions\n")
            content_parts.append(f"\n**Q: What is {title.lower()}?**\n")
            content_parts.append(f"A: {title} refers to the topic covered in this comprehensive guide.\n")

        return "".join(content_parts)

    def _generate_html_content(self, title: str, markdown: str) -> str:
        """Generate HTML content from markdown."""
        # Simple markdown to HTML conversion for testing
        html_content = markdown
        html_content = html_content.replace("# ", "<h1>").replace("\n## ", "</h1>\n<h2>")
        html_content = html_content.replace("**", "<strong>").replace("**", "</strong>")
        html_content = html_content.replace("- ", "<li>").replace("\n<li>", "</li>\n<li>")

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <meta name="description" content="Comprehensive guide to {title.lower()}">
</head>
<body>
    <main>
        {html_content}
    </main>
</body>
</html>"""


# Export for convenience
__all__ = ["MockFirecrawlService"]
