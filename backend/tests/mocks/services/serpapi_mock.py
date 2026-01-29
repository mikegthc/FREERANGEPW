"""Mock SerpService with realistic SERP responses.

This module provides a mock implementation of SerpService that returns realistic search engine results for testing
without making actual API calls.
"""

import random
from typing import Any
from unittest.mock import MagicMock


class MockSerpService:
    """Mock implementation of SerpService with realistic SERP responses.

    This mock provides 10 realistic organic search results with proper
    structure including titles, snippets, URLs, and positions.

    Usage:
        mock_service = MockSerpService()
        results = await mock_service.search(query="insurance plans")
    """

    # Realistic mock organic results
    MOCK_ORGANIC_RESULTS = [
        {
            "position": 1,
            "title": "Complete Guide to Insurance Coverage - Expert Advice & Tips",
            "link": "https://insuranceexpert.com/complete-guide",
            "snippet": "Learn everything you need to know about insurance coverage. Our comprehensive guide covers health, auto, home, and life insurance options for 2024.",
            "domain": "insuranceexpert.com",
            "displayed_link": "insuranceexpert.com › complete-guide",
        },
        {
            "position": 2,
            "title": "Best Insurance Companies 2024 - Compare Rates & Reviews",
            "link": "https://ratecompare.com/best-insurance-companies",
            "snippet": "Compare the top-rated insurance companies. Read reviews, compare quotes, and find the best coverage for your needs. Updated January 2024.",
            "domain": "ratecompare.com",
            "displayed_link": "ratecompare.com › best-insurance",
        },
        {
            "position": 3,
            "title": "How to Choose the Right Insurance Policy | Consumer Reports",
            "link": "https://consumerreports.org/insurance/choosing-policy",
            "snippet": "Independent advice on selecting insurance policies. Compare features, understand coverage options, and avoid common mistakes when buying insurance.",
            "domain": "consumerreports.org",
            "displayed_link": "consumerreports.org › insurance",
        },
        {
            "position": 4,
            "title": "Insurance Quotes Online - Get Free Quotes in Minutes",
            "link": "https://quickquote.com/insurance",
            "snippet": "Get free insurance quotes from multiple providers. Compare auto, home, health, and life insurance rates instantly. No obligation, fast results.",
            "domain": "quickquote.com",
            "displayed_link": "quickquote.com › insurance",
        },
        {
            "position": 5,
            "title": "Understanding Insurance Deductibles and Premiums",
            "link": "https://insuranceeducation.com/deductibles-premiums",
            "snippet": "Confused about deductibles and premiums? This guide explains how they work, how they affect your costs, and how to find the right balance.",
            "domain": "insuranceeducation.com",
            "displayed_link": "insuranceeducation.com › guide",
        },
        {
            "position": 6,
            "title": "Insurance Claims Process - Step by Step Guide",
            "link": "https://claimshelp.com/insurance-claims-guide",
            "snippet": "Learn how to file an insurance claim successfully. Our step-by-step guide covers documentation, timelines, and tips for faster claim resolution.",
            "domain": "claimshelp.com",
            "displayed_link": "claimshelp.com › guide",
        },
        {
            "position": 7,
            "title": "Types of Insurance You Need in 2024 - Financial Planning",
            "link": "https://financialplanner.com/insurance-types",
            "snippet": "Discover which types of insurance are essential for your financial security. Health, life, disability, and property insurance explained.",
            "domain": "financialplanner.com",
            "displayed_link": "financialplanner.com › insurance",
        },
        {
            "position": 8,
            "title": "Insurance Policy Terms Explained - Glossary",
            "link": "https://insuranceglossary.com/terms",
            "snippet": "Comprehensive glossary of insurance terms. Understand policy language, coverage types, and industry jargon with our easy-to-follow definitions.",
            "domain": "insuranceglossary.com",
            "displayed_link": "insuranceglossary.com › terms",
        },
        {
            "position": 9,
            "title": "Affordable Insurance Options for Families",
            "link": "https://familyinsurance.com/affordable-options",
            "snippet": "Find budget-friendly insurance solutions for your family. Compare plans, discover discounts, and protect your loved ones without breaking the bank.",
            "domain": "familyinsurance.com",
            "displayed_link": "familyinsurance.com › affordable",
        },
        {
            "position": 10,
            "title": "Insurance Regulations and Consumer Rights",
            "link": "https://insurancelaw.com/regulations-rights",
            "snippet": "Know your rights as an insurance consumer. Learn about regulations, filing complaints, and protecting yourself from unfair practices.",
            "domain": "insurancelaw.com",
            "displayed_link": "insurancelaw.com › rights",
        },
    ]

    # Mock People Also Ask questions
    MOCK_PAA_QUESTIONS = [
        "What is the best type of insurance to have?",
        "How much does insurance cost per month?",
        "What are the 4 main types of insurance?",
        "Is it worth getting insurance?",
        "How do I choose the right insurance plan?",
        "What factors affect insurance premiums?",
    ]

    # Mock Related Searches
    MOCK_RELATED_SEARCHES = [
        "best insurance companies",
        "insurance quotes online",
        "cheap insurance near me",
        "insurance comparison websites",
        "insurance coverage types",
        "how to file insurance claim",
        "insurance policy meaning",
        "insurance premium calculator",
    ]

    def __init__(self, mock: bool = True, worker_ctx: dict | None = None):
        """Initialize mock SERP service.

        Args:
            mock: Always True for mock service
            worker_ctx: Optional worker context (for API compatibility)
        """
        self.mock = True
        self.worker_ctx = worker_ctx
        self.client = MagicMock()

    async def search(
        self,
        query: str,
        num_results: int = 10,
        country_code: str = "us",
        language_code: str = "en",
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock SERP results.

        Args:
            query: Search query string
            num_results: Number of results to return (max 10)
            country_code: Country for localized results
            language_code: Language for results
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing organic_results and metadata
        """
        results = self.MOCK_ORGANIC_RESULTS[:min(num_results, 10)]

        # Customize titles/snippets with the query
        customized_results = []
        for result in results:
            customized = result.copy()
            # Add some variation
            if random.random() > 0.7:
                customized["title"] = f"{query.title()} - {customized['title']}"
            customized_results.append(customized)

        return {
            "organic_results": customized_results,
            "search_metadata": {
                "query": query,
                "total_results": random.randint(100000, 10000000),
                "country": country_code,
                "language": language_code,
            },
            "people_also_ask": random.sample(
                self.MOCK_PAA_QUESTIONS, min(4, len(self.MOCK_PAA_QUESTIONS))
            ),
            "related_searches": random.sample(
                self.MOCK_RELATED_SEARCHES, min(6, len(self.MOCK_RELATED_SEARCHES))
            ),
        }

    async def get_google_autocomplete_suggestions(
        self,
        query: str,
        country_code: str = "us",
        language_code: str = "en",
        **kwargs,
    ) -> list[str]:
        """Return mock autocomplete suggestions.

        Args:
            query: Partial search query
            country_code: Country for localized suggestions
            language_code: Language for suggestions
            **kwargs: Additional parameters (ignored)

        Returns:
            List of autocomplete suggestions
        """
        base_suggestions = [
            f"{query} near me",
            f"{query} cost",
            f"{query} reviews",
            f"{query} comparison",
            f"{query} online",
            f"best {query}",
            f"{query} for beginners",
            f"{query} tips",
        ]
        return base_suggestions[:8]

    async def close(self):
        """Close the mock service (no-op)."""
        pass


# Export for convenience
__all__ = ["MockSerpService"]
