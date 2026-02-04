"""Tests for StatusCache class."""

import json
from unittest.mock import patch

import pytest
from arq import ArqRedis

from src.app.services.processing_status_service import StatusCache


class TestStatusCacheInit:
    """Tests for StatusCache.__init__."""

    def test_init_stores_redis_and_document_id(self, arq_redis: ArqRedis) -> None:
        """Redis client and document_id are stored as instance attributes."""
        cache = StatusCache(arq_redis, document_id=42)

        assert cache.redis is arq_redis
        assert cache.document_id == 42

    def test_init_formats_cache_key_with_document_id(self, arq_redis: ArqRedis) -> None:
        """Cache key is formatted as 'brief_status_cache:{document_id}'."""
        cache = StatusCache(arq_redis, document_id=123)

        assert cache._cache_key == "brief_status_cache:123"

    def test_init_formats_rate_limit_cache_key_with_document_id(
        self, arq_redis: ArqRedis
    ) -> None:
        """Rate limit cache key is formatted as 'brief_status_rate_limit_cache:{document_id}'."""
        cache = StatusCache(arq_redis, document_id=456)

        assert cache._rate_limit_cache_key == "brief_status_rate_limit_cache:456"


class TestStatusCacheGet:
    """Tests for StatusCache.get method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_returns_cached_data_when_cache_exists_with_positive_ttl(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns cached dict when cache exists and TTL is positive."""
        cache = StatusCache(arq_redis, document_id=42)
        expected_data = {"brief_id": 42, "status": "processing", "progress": 50.0}
        await arq_redis.setex(cache._cache_key, 10, json.dumps(expected_data))

        result = await cache.get()

        assert result == {"brief_id": 42, "status": "processing", "progress": 50.0}

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_returns_none_when_cache_key_does_not_exist(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when cache key doesn't exist in Redis."""
        cache = StatusCache(arq_redis, document_id=999)

        result = await cache.get()

        assert result is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_returns_none_when_ttl_is_expired(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when cache TTL has expired (key deleted by Redis)."""
        cache = StatusCache(arq_redis, document_id=42)
        # Set with 0 TTL means key is not set or immediately expired
        await arq_redis.set(cache._cache_key, json.dumps({"status": "old"}))
        await arq_redis.expire(cache._cache_key, 0)

        result = await cache.get()

        assert result is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_decodes_bytes_data_to_dict(self, arq_redis: ArqRedis) -> None:
        """Correctly decodes bytes response from Redis to dict."""
        cache = StatusCache(arq_redis, document_id=42)
        data = {"brief_id": 42, "tasks": {"serp_search": {"completed": True}}}
        # FakeRedis stores as bytes by default
        await arq_redis.setex(cache._cache_key, 10, json.dumps(data))

        result = await cache.get()

        assert result == {"brief_id": 42, "tasks": {"serp_search": {"completed": True}}}

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_handles_complex_nested_data(self, arq_redis: ArqRedis) -> None:
        """Correctly parses complex nested JSON structures."""
        cache = StatusCache(arq_redis, document_id=42)
        complex_data = {
            "brief_id": 42,
            "status": "processing",
            "progress": 75.5,
            "current_task": "content_analysis",
            "tasks": {
                "serp_search": {
                    "completed": True,
                    "started_at": "2024-01-01T10:00:00",
                    "completed_at": "2024-01-01T10:05:00",
                },
                "content_analysis": {
                    "completed": False,
                    "started_at": "2024-01-01T10:05:00",
                    "completed_at": None,
                },
            },
            "errors": [
                {"task": "keyword_extraction", "error": "Rate limited", "timestamp": "2024-01-01T10:03:00"}
            ],
        }
        await arq_redis.setex(cache._cache_key, 10, json.dumps(complex_data))

        result = await cache.get()

        assert result == {
            "brief_id": 42,
            "status": "processing",
            "progress": 75.5,
            "current_task": "content_analysis",
            "tasks": {
                "serp_search": {
                    "completed": True,
                    "started_at": "2024-01-01T10:00:00",
                    "completed_at": "2024-01-01T10:05:00",
                },
                "content_analysis": {
                    "completed": False,
                    "started_at": "2024-01-01T10:05:00",
                    "completed_at": None,
                },
            },
            "errors": [
                {"task": "keyword_extraction", "error": "Rate limited", "timestamp": "2024-01-01T10:03:00"}
            ],
        }

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_returns_none_on_redis_error(self, arq_redis: ArqRedis) -> None:
        """Returns None when Redis operation raises an exception."""
        cache = StatusCache(arq_redis, document_id=42)

        with patch.object(cache.redis, "pipeline", side_effect=Exception("Connection refused")):
            result = await cache.get()

        assert result is None


class TestStatusCacheGetRateLimited:
    """Tests for StatusCache.get_rate_limited method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_rate_limited_returns_cached_data_when_exists(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns cached dict when rate limit cache exists."""
        cache = StatusCache(arq_redis, document_id=42)
        expected_data = {"brief_id": 42, "status": "processing", "progress": 25.0}
        await arq_redis.set(cache._rate_limit_cache_key, json.dumps(expected_data))

        result = await cache.get_rate_limited()

        assert result == {"brief_id": 42, "status": "processing", "progress": 25.0}

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_rate_limited_returns_none_when_cache_empty(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when rate limit cache key doesn't exist."""
        cache = StatusCache(arq_redis, document_id=888)

        result = await cache.get_rate_limited()

        assert result is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_rate_limited_decodes_bytes_data_to_dict(
        self, arq_redis: ArqRedis
    ) -> None:
        """Correctly decodes bytes response from Redis to dict."""
        cache = StatusCache(arq_redis, document_id=42)
        data = {"brief_id": 42, "errors": [{"task": "ai_insights", "error": "Timeout"}]}
        await arq_redis.set(cache._rate_limit_cache_key, json.dumps(data))

        result = await cache.get_rate_limited()

        assert result == {"brief_id": 42, "errors": [{"task": "ai_insights", "error": "Timeout"}]}

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_rate_limited_returns_none_on_redis_error(
        self, arq_redis: ArqRedis
    ) -> None:
        """Returns None when Redis operation raises an exception."""
        cache = StatusCache(arq_redis, document_id=42)

        with patch.object(cache.redis, "get", side_effect=Exception("Connection timeout")):
            result = await cache.get_rate_limited()

        assert result is None


class TestStatusCacheSet:
    """Tests for StatusCache.set method."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_stores_in_normal_cache_with_correct_ttl(
        self, arq_redis: ArqRedis
    ) -> None:
        """Stores data in normal cache with 2 second TTL."""
        cache = StatusCache(arq_redis, document_id=42)
        data = {"brief_id": 42, "status": "completed"}

        await cache.set(data)

        stored = await arq_redis.get(cache._cache_key)
        ttl = await arq_redis.ttl(cache._cache_key)
        assert json.loads(stored) == {"brief_id": 42, "status": "completed"}
        assert StatusCache.NORMAL_CACHE_TTL - 1 <= ttl <= StatusCache.NORMAL_CACHE_TTL

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_stores_in_rate_limit_cache_with_correct_ttl(
        self, arq_redis: ArqRedis
    ) -> None:
        """Stores data in rate limit cache with 10 second TTL."""
        cache = StatusCache(arq_redis, document_id=42)
        data = {"brief_id": 42, "status": "processing"}

        await cache.set(data)

        stored = await arq_redis.get(cache._rate_limit_cache_key)
        ttl = await arq_redis.ttl(cache._rate_limit_cache_key)
        assert json.loads(stored) == {"brief_id": 42, "status": "processing"}
        assert StatusCache.RATE_LIMIT_CACHE_TTL - 1 <= ttl <= StatusCache.RATE_LIMIT_CACHE_TTL

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_serializes_complex_data_as_json(
        self, arq_redis: ArqRedis
    ) -> None:
        """Complex nested data is properly JSON serialized."""
        cache = StatusCache(arq_redis, document_id=42)
        complex_data = {
            "brief_id": 42,
            "status": "processing",
            "progress": 66.67,
            "tasks": {
                "serp_search": {"completed": True, "status": "completed"},
                "content_analysis": {"completed": False, "status": "in_progress"},
            },
            "errors": [],
            "started_at": "2024-01-01T10:00:00",
            "updated_at": "2024-01-01T10:30:00",
        }

        await cache.set(complex_data)

        stored_normal = await arq_redis.get(cache._cache_key)
        stored_rate_limit = await arq_redis.get(cache._rate_limit_cache_key)
        assert json.loads(stored_normal) == {
            "brief_id": 42,
            "status": "processing",
            "progress": 66.67,
            "tasks": {
                "serp_search": {"completed": True, "status": "completed"},
                "content_analysis": {"completed": False, "status": "in_progress"},
            },
            "errors": [],
            "started_at": "2024-01-01T10:00:00",
            "updated_at": "2024-01-01T10:30:00",
        }
        assert json.loads(stored_rate_limit) == json.loads(stored_normal)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_handles_redis_error_gracefully(
        self, arq_redis: ArqRedis
    ) -> None:
        """Does not raise exception when Redis operation fails."""
        cache = StatusCache(arq_redis, document_id=42)
        data = {"brief_id": 42, "status": "processing"}

        with patch.object(cache.redis, "pipeline", side_effect=Exception("Redis unavailable")):
            # Should not raise
            await cache.set(data)

        # Verify no data was stored (due to error)
        stored = await arq_redis.get(cache._cache_key)
        assert stored is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_overwrites_existing_cache(self, arq_redis: ArqRedis) -> None:
        """Overwrites existing cached data with new data."""
        cache = StatusCache(arq_redis, document_id=42)
        old_data = {"brief_id": 42, "status": "pending", "progress": 0}
        new_data = {"brief_id": 42, "status": "completed", "progress": 100}

        await cache.set(old_data)
        await cache.set(new_data)

        stored = await arq_redis.get(cache._cache_key)
        assert json.loads(stored) == {"brief_id": 42, "status": "completed", "progress": 100}
