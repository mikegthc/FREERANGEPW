"""Mock SemrushService with realistic keyword data responses.

This module provides a mock implementation of SemrushService that returns realistic keyword metrics for testing without
making actual API calls.
"""

import random
from typing import Any
from unittest.mock import MagicMock


class MockSemrushService:
    """Mock implementation of SemrushService with realistic keyword data.

    This mock provides realistic keyword metrics including search volume,
    keyword difficulty, CPC, and search intent.

    Usage:
        mock_service = MockSemrushService()
        data = await mock_service.get_keyword_data(keywords=["insurance"])
    """

    # Sample keyword data with realistic metrics
    SAMPLE_KEYWORD_DATA: dict[str, dict[str, Any]] = {
        "insurance": {"volume": 450000, "kd": 85, "cpc": 12.50, "intent": "01"},
        "car insurance": {"volume": 301000, "kd": 78, "cpc": 28.00, "intent": "01"},
        "health insurance": {"volume": 246000, "kd": 82, "cpc": 15.75, "intent": "01"},
        "life insurance": {"volume": 165000, "kd": 75, "cpc": 18.50, "intent": "01"},
        "home insurance": {"volume": 135000, "kd": 72, "cpc": 22.00, "intent": "01"},
        "insurance quotes": {"volume": 110000, "kd": 80, "cpc": 35.00, "intent": "10"},
        "cheap insurance": {"volume": 90500, "kd": 68, "cpc": 8.75, "intent": "10"},
        "best insurance": {"volume": 74000, "kd": 65, "cpc": 14.25, "intent": "00"},
        "insurance rates": {"volume": 60500, "kd": 70, "cpc": 20.00, "intent": "00"},
        "insurance comparison": {
            "volume": 49500,
            "kd": 62,
            "cpc": 25.00,
            "intent": "00",
        },
    }

    # Intent codes: 00=informational, 01=navigational, 10=commercial, 11=transactional

    def __init__(self, mock: bool = True, worker_ctx: dict | None = None):
        """Initialize mock Semrush service.

        Args:
            mock: Always True for mock service
            worker_ctx: Optional worker context (for API compatibility)
        """
        self.mock = True
        self.worker_ctx = worker_ctx
        self.client = MagicMock()

    async def get_keyword_data(
        self,
        keywords: list[str],
        database: str = "us",
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock keyword data with metrics.

        Args:
            keywords: List of keywords to get data for
            database: Semrush database/country code
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing keyword data and metrics
        """
        data = []
        for keyword in keywords:
            keyword_lower = keyword.lower()

            # Use predefined data if available, otherwise generate random
            if keyword_lower in self.SAMPLE_KEYWORD_DATA:
                kw_data = self.SAMPLE_KEYWORD_DATA[keyword_lower]
                data.append(
                    {
                        "keyword": keyword,
                        "volume": kw_data["volume"],
                        "kd": kw_data["kd"],
                        "cpc": kw_data["cpc"],
                        "intents": kw_data["intent"],
                        "competition": round(kw_data["kd"] / 100, 2),
                    }
                )
            else:
                # Generate realistic random data
                data.append(
                    {
                        "keyword": keyword,
                        "volume": random.randint(100, 50000),
                        "kd": random.randint(20, 90),
                        "cpc": round(random.uniform(0.5, 30.0), 2),
                        "intents": random.choice(["00", "01", "10", "11"]),
                        "competition": round(random.uniform(0.1, 1.0), 2),
                    }
                )

        return {
            "data": data,
            "error": None,
            "database": database,
            "total_keywords": len(keywords),
        }

    async def get_related_keywords(
        self,
        keyword: str,
        database: str = "us",
        limit: int = 20,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock related keywords.

        Args:
            keyword: Seed keyword
            database: Semrush database/country code
            limit: Maximum number of related keywords
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing related keywords with metrics
        """
        # Generate related keyword variations
        prefixes = ["best", "cheap", "top", "affordable", "online"]
        suffixes = ["quotes", "rates", "near me", "comparison", "reviews"]
        modifiers = ["for families", "for seniors", "for students", "2024"]

        related = []

        # Add prefix variations
        for prefix in prefixes[:3]:
            related.append(f"{prefix} {keyword}")

        # Add suffix variations
        for suffix in suffixes[:3]:
            related.append(f"{keyword} {suffix}")

        # Add modifier variations
        for modifier in modifiers[:2]:
            related.append(f"{keyword} {modifier}")

        # Trim to limit
        related = related[:limit]

        # Add metrics to each
        data = []
        for kw in related:
            data.append(
                {
                    "keyword": kw,
                    "volume": random.randint(500, 30000),
                    "kd": random.randint(30, 80),
                    "cpc": round(random.uniform(1.0, 25.0), 2),
                    "intents": random.choice(["00", "01", "10", "11"]),
                }
            )

        return {
            "data": data,
            "seed_keyword": keyword,
            "database": database,
            "total": len(data),
        }

    async def get_related_questions(
        self,
        keyword: str,
        database: str = "us",
        limit: int = 10,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock question-format keywords.

        Args:
            keyword: Seed keyword
            database: Semrush database/country code
            limit: Maximum number of questions
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing question keywords with metrics
        """
        question_templates = [
            f"what is {keyword}",
            f"how does {keyword} work",
            f"why is {keyword} important",
            f"when should I get {keyword}",
            f"how much does {keyword} cost",
            f"what are the types of {keyword}",
            f"how to choose {keyword}",
            f"is {keyword} worth it",
            f"what does {keyword} cover",
            f"how to compare {keyword}",
        ]

        questions = question_templates[:limit]

        data = []
        for question in questions:
            data.append(
                {
                    "keyword": question,
                    "volume": random.randint(100, 10000),
                    "kd": random.randint(20, 60),
                    "cpc": round(random.uniform(0.5, 15.0), 2),
                    "intents": "00",  # Questions are typically informational
                }
            )

        return {
            "data": data,
            "seed_keyword": keyword,
            "database": database,
            "total": len(data),
        }

    async def get_domain_organic_keywords(
        self,
        domain: str,
        database: str = "us",
        limit: int = 100,
        **kwargs,
    ) -> dict[str, Any]:
        """Return mock organic keywords for a domain.

        Args:
            domain: Domain to analyze
            database: Semrush database/country code
            limit: Maximum number of keywords
            **kwargs: Additional parameters (ignored)

        Returns:
            Dict containing domain's organic keywords with rankings
        """
        keywords = list(self.SAMPLE_KEYWORD_DATA.keys())
        data = []

        for i, kw in enumerate(keywords[:limit]):
            kw_data = self.SAMPLE_KEYWORD_DATA[kw]
            data.append(
                {
                    "keyword": kw,
                    "position": random.randint(1, 50),
                    "volume": kw_data["volume"],
                    "kd": kw_data["kd"],
                    "cpc": kw_data["cpc"],
                    "url": f"https://{domain}/{kw.replace(' ', '-')}",
                    "traffic": random.randint(100, 5000),
                    "traffic_percent": round(random.uniform(0.1, 5.0), 2),
                }
            )

        return {
            "data": data,
            "domain": domain,
            "database": database,
            "total": len(data),
        }


# Export for convenience
__all__ = ["MockSemrushService"]
