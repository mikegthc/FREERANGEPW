"""Tests for RateLimiter class."""

from unittest.mock import patch

import pytest
from arq import ArqRedis

from src.app.services.processing_status_service import RateLimiter


class TestRateLimiterInit:
    """Tests for RateLimiter.__init__."""

    def test_init_stores_redis_and_document_id(self, arq_redis: ArqRedis) -> None:
        """Redis client and document_id are stored as instance attributes."""
        limiter = RateLimiter(arq_redis, document_id=42)

        assert limiter.redis is arq_redis
        assert limiter.document_id == 42

    def test_init_formats_poll_key_with_document_id(self, arq_redis: ArqRedis) -> None:
        """Poll key is formatted as 'brief_status_poll:{document_id}'."""
        limiter = RateLimiter(arq_redis, document_id=123)

        assert limiter._poll_key == "brief_status_poll:123"


class TestRateLimiterCheckAndIncrement:
    """Tests for RateLimiter.check_and_increment method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_first_call_returns_not_limited_and_count_1(
        self, arq_redis: ArqRedis
    ) -> None:
        """First call returns (False, 1) - not rate limited with count of 1."""
        limiter = RateLimiter(arq_redis, document_id=42)

        result = await limiter.check_and_increment()

        assert result == (False, 1)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_sets_ttl_on_first_call(
        self, arq_redis: ArqRedis
    ) -> None:
        """TTL is set to WINDOW_SECONDS (10) on first call."""
        limiter = RateLimiter(arq_redis, document_id=42)

        await limiter.check_and_increment()

        ttl = await arq_redis.ttl(limiter._poll_key)
        assert ttl == RateLimiter.WINDOW_SECONDS

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_does_not_reset_ttl_on_subsequent_calls(
        self, arq_redis: ArqRedis
    ) -> None:
        """TTL is only set on first call, not reset on subsequent calls."""
        limiter = RateLimiter(arq_redis, document_id=42)

        # First call sets TTL
        await limiter.check_and_increment()
        initial_ttl = await arq_redis.ttl(limiter._poll_key)

        # Second call should not reset TTL (TTL should be <= initial)
        await limiter.check_and_increment()
        second_ttl = await arq_redis.ttl(limiter._poll_key)

        assert initial_ttl == RateLimiter.WINDOW_SECONDS
        assert second_ttl <= initial_ttl

    @pytest.mark.asyncio
    @pytest.mark.unit
    @pytest.mark.parametrize(
        "call_number,expected_is_limited",
        [
            (1, False),
            (2, False),
            (3, False),
            (4, False),
            (5, False),
        ],
    )
    async def test_check_and_increment_returns_not_limited_for_counts_up_to_max_requests(
        self, arq_redis: ArqRedis, call_number: int, expected_is_limited: bool
    ) -> None:
        """Returns (False, n) for counts 1 through MAX_REQUESTS (5)."""
        limiter = RateLimiter(arq_redis, document_id=42)

        # Make calls up to call_number
        for _ in range(call_number - 1):
            await limiter.check_and_increment()

        result = await limiter.check_and_increment()

        assert result == (expected_is_limited, call_number)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_returns_limited_when_count_exceeds_max_requests(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns (True, 6) when count exceeds MAX_REQUESTS (5)."""
        limiter = RateLimiter(arq_redis, document_id=42)

        # Make 5 calls (up to MAX_REQUESTS)
        for _ in range(RateLimiter.MAX_REQUESTS):
            await limiter.check_and_increment()

        # 6th call should be rate limited
        result = await limiter.check_and_increment()

        assert result == (True, 6)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_increments_count_on_each_call(
        self, arq_redis: ArqRedis
    ) -> None:
        """Count increases sequentially with each call."""
        limiter = RateLimiter(arq_redis, document_id=42)

        result1 = await limiter.check_and_increment()
        result2 = await limiter.check_and_increment()
        result3 = await limiter.check_and_increment()

        assert result1 == (False, 1)
        assert result2 == (False, 2)
        assert result3 == (False, 3)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_returns_false_and_zero_on_redis_error(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns (False, 0) when Redis operation raises an exception."""
        limiter = RateLimiter(arq_redis, document_id=42)

        with patch.object(limiter.redis, "incr", side_effect=Exception("Connection refused")):
            result = await limiter.check_and_increment()

        assert result == (False, 0)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_and_increment_separate_document_ids_have_separate_counts(
        self, arq_redis: ArqRedis
    ) -> None:
        """Different document_ids maintain separate rate limit counters."""
        limiter1 = RateLimiter(arq_redis, document_id=1)
        limiter2 = RateLimiter(arq_redis, document_id=2)

        # Make 3 calls for document 1
        await limiter1.check_and_increment()
        await limiter1.check_and_increment()
        result1 = await limiter1.check_and_increment()

        # First call for document 2 should start at 1
        result2 = await limiter2.check_and_increment()

        assert result1 == (False, 3)
        assert result2 == (False, 1)
