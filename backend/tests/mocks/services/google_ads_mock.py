"""Mock GoogleAdsService with realistic keyword ideas responses.

This module provides a mock implementation of GoogleAdsService that returns realistic keyword suggestions for testing
without making actual API calls.
"""

import random
from typing import Any
from unittest.mock import MagicMock


class MockGoogleAdsService:
    """Mock implementation of GoogleAdsService with realistic keyword ideas.

    This mock provides realistic keyword suggestions with metrics
    similar to what the Google Ads Keyword Planner would return.

    Usage:
        mock_service = MockGoogleAdsService()
        ideas = await mock_service.get_keyword_ideas(
            customer_id="123",
            keyword_texts=["insurance"]
        )
    """

    # Sample keyword ideas with realistic metrics
    SAMPLE_KEYWORD_IDEAS = [
        {
            "text": "insurance quotes",
            "avg_monthly_searches": 110000,
            "competition": "HIGH",
            "low_bid": 15.0,
            "high_bid": 45.0,
        },
        {
            "text": "cheap insurance",
            "avg_monthly_searches": 90500,
            "competition": "HIGH",
            "low_bid": 8.0,
            "high_bid": 25.0,
        },
        {
            "text": "insurance near me",
            "avg_monthly_searches": 74000,
            "competition": "MEDIUM",
            "low_bid": 12.0,
            "high_bid": 35.0,
        },
        {
            "text": "insurance comparison",
            "avg_monthly_searches": 49500,
            "competition": "HIGH",
            "low_bid": 18.0,
            "high_bid": 50.0,
        },
        {
            "text": "online insurance",
            "avg_monthly_searches": 40500,
            "competition": "MEDIUM",
            "low_bid": 10.0,
            "high_bid": 30.0,
        },
        {
            "text": "insurance rates",
            "avg_monthly_searches": 60500,
            "competition": "HIGH",
            "low_bid": 14.0,
            "high_bid": 40.0,
        },
        {
            "text": "best insurance companies",
            "avg_monthly_searches": 33100,
            "competition": "MEDIUM",
            "low_bid": 8.0,
            "high_bid": 28.0,
        },
        {
            "text": "insurance policy",
            "avg_monthly_searches": 27100,
            "competition": "LOW",
            "low_bid": 5.0,
            "high_bid": 18.0,
        },
        {
            "text": "insurance coverage",
            "avg_monthly_searches": 22200,
            "competition": "MEDIUM",
            "low_bid": 7.0,
            "high_bid": 22.0,
        },
        {
            "text": "get insurance quote",
            "avg_monthly_searches": 18100,
            "competition": "HIGH",
            "low_bid": 20.0,
            "high_bid": 55.0,
        },
    ]

    def __init__(self, worker_ctx: dict | None = None):
        """Initialize mock Google Ads service.

        Args:
            worker_ctx: Optional worker context (for API compatibility)
        """
        self.worker_ctx = worker_ctx
        self.client = MagicMock()

    async def get_keyword_ideas(
        self,
        customer_id: str,
        language: str = "en",
        keyword_texts: list[str] | None = None,
        page_url: str | None = None,
        country_code: str = "US",
        **kwargs,
    ) -> list[dict[str, Any]]:
        """Return mock keyword ideas.

        Args:
            customer_id: Google Ads customer ID
            language: Language code for suggestions
            keyword_texts: Seed keywords
            page_url: URL to analyze for keyword ideas
            country_code: Country code for localized suggestions
            **kwargs: Additional parameters (ignored)

        Returns:
            List of keyword idea dicts with metrics
        """
        ideas = []

        # Add variations based on seed keywords if provided
        if keyword_texts:
            for seed in keyword_texts[:3]:  # Limit to first 3 seeds
                seed_lower = seed.lower()

                # Add basic variations
                variations = [
                    f"{seed_lower} quotes",
                    f"best {seed_lower}",
                    f"cheap {seed_lower}",
                    f"{seed_lower} near me",
                    f"{seed_lower} online",
                    f"{seed_lower} comparison",
                    f"{seed_lower} rates",
                    f"get {seed_lower}",
                ]

                for var in variations:
                    ideas.append(
                        {
                            "text": var,
                            "avg_monthly_searches": random.randint(1000, 100000),
                            "competition": random.choice(["LOW", "MEDIUM", "HIGH"]),
                            "competition_index": random.randint(1, 100),
                            "low_top_of_page_bid": round(random.uniform(1.0, 20.0), 2),
                            "high_top_of_page_bid": round(random.uniform(20.0, 60.0), 2),
                        }
                    )

        # Add sample ideas
        for idea in self.SAMPLE_KEYWORD_IDEAS:
            ideas.append(
                {
                    "text": idea["text"],
                    "avg_monthly_searches": idea["avg_monthly_searches"],
                    "competition": idea["competition"],
                    "competition_index": random.randint(1, 100),
                    "low_top_of_page_bid": idea["low_bid"],
                    "high_top_of_page_bid": idea["high_bid"],
                }
            )

        # Remove duplicates and limit results
        seen = set()
        unique_ideas = []
        for idea in ideas:
            if idea["text"] not in seen:
                seen.add(idea["text"])
                unique_ideas.append(idea)

        return unique_ideas[:50]  # Limit to 50 ideas

    async def get_keyword_metrics(
        self,
        customer_id: str,
        keywords: list[str],
        language: str = "en",
        country_code: str = "US",
        **kwargs,
    ) -> list[dict[str, Any]]:
        """Return mock keyword metrics.

        Args:
            customer_id: Google Ads customer ID
            keywords: Keywords to get metrics for
            language: Language code
            country_code: Country code
            **kwargs: Additional parameters (ignored)

        Returns:
            List of keyword metrics dicts
        """
        metrics = []
        for keyword in keywords:
            metrics.append(
                {
                    "text": keyword,
                    "avg_monthly_searches": random.randint(100, 50000),
                    "competition": random.choice(["LOW", "MEDIUM", "HIGH"]),
                    "competition_index": random.randint(1, 100),
                    "low_top_of_page_bid": round(random.uniform(1.0, 15.0), 2),
                    "high_top_of_page_bid": round(random.uniform(15.0, 50.0), 2),
                }
            )
        return metrics


# Export for convenience
__all__ = ["MockGoogleAdsService"]
