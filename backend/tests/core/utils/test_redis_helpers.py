"""Tests for Redis helpers module.

Tests cover:
- safe_hset: Safe hash field set with error handling
- safe_hmset: Safe hash multi-set with WRONGTYPE recovery
- safe_hget: Safe hash field get with default fallback
- safe_hgetall: Safe hash get all with default fallback
- ensure_hash_key: Ensure key exists as hash type
- check_key_type: Type checking with optional deletion and retrieval
- is_valid_key_type: Simple type validation
- update_task_status: Task status updates with metadata
- get_arq_job_status: ARQ job status for string/hash types
"""

import json
from collections.abc import Awaitable
from typing import Any, cast

import pytest
from fakeredis.aioredis import FakeRedis

from src.app.core.utils.redis_helpers import (
    check_key_type,
    ensure_hash_key,
    get_arq_job_status,
    is_valid_key_type,
    safe_hget,
    safe_hgetall,
    safe_hmset,
    safe_hset,
    update_task_status,
)


@pytest.mark.unit
@pytest.mark.asyncio
class TestSafeHset:
    """Tests for safe_hset() function."""

    async def test_hset_new_key_creates_hash(self, redis_client: FakeRedis) -> None:
        """Test that hset creates a new hash key when key doesn't exist."""
        result = await safe_hset(redis_client, "test:key", "field1", "value1")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"
        value = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "field1"))
        assert value == b"value1"

    async def test_hset_existing_hash_updates_field(self, redis_client: FakeRedis) -> None:
        """Test that hset updates existing hash field."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "old_value"))

        result = await safe_hset(redis_client, "test:key", "field1", "new_value")

        assert result is True
        value = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "field1"))
        assert value == b"new_value"

    async def test_hset_wrong_type_recovers(self, redis_client: FakeRedis) -> None:
        """Test that hset recovers when key is wrong type (string instead of hash)."""
        await redis_client.set("test:key", "string_value")

        result = await safe_hset(redis_client, "test:key", "field1", "value1")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"
        value = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "field1"))
        assert value == b"value1"

    @pytest.mark.parametrize(
        ("value", "expected_stored"),
        [
            ("string_value", "string_value"),
            (123, "123"),
            (45.67, "45.67"),
            (True, "True"),
            (None, "None"),
            ({"key": "value"}, "{'key': 'value'}"),
        ],
        ids=["string", "int", "float", "bool", "none", "dict"],
    )
    async def test_hset_converts_values_to_string(
        self,
        redis_client: FakeRedis,
        value: Any,
        expected_stored: str,
    ) -> None:
        """Test that hset converts various value types to strings."""
        result = await safe_hset(redis_client, "test:key", "field", value)

        assert result is True
        stored = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "field"))
        assert stored is not None
        assert stored.decode("utf-8") == expected_stored

    async def test_hset_sets_expiration(self, redis_client: FakeRedis) -> None:
        """Test that hset sets key expiration."""
        await safe_hset(redis_client, "test:key", "field1", "value1", expire_seconds=60)

        ttl = await redis_client.ttl("test:key")
        assert 0 < ttl <= 60

    @pytest.mark.parametrize("expire_seconds", [60, 300, 3600, 86400])
    async def test_hset_custom_expiration(
        self, redis_client: FakeRedis, expire_seconds: int
    ) -> None:
        """Test hset with various custom expiration values."""
        await safe_hset(redis_client, "test:key", "field1", "value1", expire_seconds=expire_seconds)

        ttl = await redis_client.ttl("test:key")
        assert 0 < ttl <= expire_seconds


@pytest.mark.unit
@pytest.mark.asyncio
class TestSafeHmset:
    """Tests for safe_hmset() function."""

    async def test_hmset_new_key_creates_hash(self, redis_client: FakeRedis) -> None:
        """Test that hmset creates a new hash with multiple fields."""
        mapping = {"field1": "value1", "field2": "value2"}

        result = await safe_hmset(redis_client, "test:key", mapping)

        assert result is True
        all_fields = await cast(Awaitable[dict[bytes, bytes]], redis_client.hgetall("test:key"))
        assert all_fields[b"field1"] == b"value1"
        assert all_fields[b"field2"] == b"value2"

    async def test_hmset_updates_existing_hash(self, redis_client: FakeRedis) -> None:
        """Test that hmset updates existing hash fields."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "old_value"))
        mapping = {"field1": "new_value", "field2": "value2"}

        result = await safe_hmset(redis_client, "test:key", mapping)

        assert result is True
        value = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "field1"))
        assert value == b"new_value"

    async def test_hmset_wrong_type_recovers_and_creates_hash(self, redis_client: FakeRedis) -> None:
        """Test that hmset recovers when key is wrong type."""
        await redis_client.set("test:key", "string_value")
        mapping = {"field1": "value1"}

        result = await safe_hmset(redis_client, "test:key", mapping)

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"

    @pytest.mark.parametrize(
        "mapping",
        [
            {"field1": 123, "field2": 45.67},
            {"field1": True, "field2": False},
            {"field1": None, "field2": "value"},
        ],
        ids=["numbers", "booleans", "none_mixed"],
    )
    async def test_hmset_converts_all_values_to_strings(
        self, redis_client: FakeRedis, mapping: dict[str, Any]
    ) -> None:
        """Test that hmset converts all mapping values to strings."""
        result = await safe_hmset(redis_client, "test:key", mapping)

        assert result is True
        all_fields = await cast(Awaitable[dict[bytes, bytes]], redis_client.hgetall("test:key"))
        for key, value in mapping.items():
            assert all_fields[key.encode()] == str(value).encode()

    async def test_hmset_empty_mapping_returns_false(self, redis_client: FakeRedis) -> None:
        """Test that hmset with empty mapping returns False (Redis requires at least one field)."""
        result = await safe_hmset(redis_client, "test:key", {})

        # Redis hmset with empty mapping is invalid, so the function returns False
        assert result is False

    async def test_hmset_sets_expiration(self, redis_client: FakeRedis) -> None:
        """Test that hmset sets key expiration."""
        await safe_hmset(redis_client, "test:key", {"field": "value"}, expire_seconds=120)

        ttl = await redis_client.ttl("test:key")
        assert 0 < ttl <= 120


@pytest.mark.unit
@pytest.mark.asyncio
class TestSafeHget:
    """Tests for safe_hget() function."""

    async def test_hget_existing_field_returns_value(self, redis_client: FakeRedis) -> None:
        """Test that hget returns existing field value."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "value1"))

        result = await safe_hget(redis_client, "test:key", "field1")

        assert result == "value1"

    async def test_hget_nonexistent_key_returns_default(self, redis_client: FakeRedis) -> None:
        """Test that hget returns default when key doesn't exist."""
        result = await safe_hget(redis_client, "nonexistent:key", "field1")

        assert result is None

    async def test_hget_nonexistent_field_returns_default(self, redis_client: FakeRedis) -> None:
        """Test that hget returns default when field doesn't exist."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "value1"))

        result = await safe_hget(redis_client, "test:key", "nonexistent_field")

        assert result is None

    @pytest.mark.parametrize(
        ("default", "expected"),
        [
            (None, None),
            ("fallback", "fallback"),
            (0, 0),
            ({"key": "value"}, {"key": "value"}),
            ([], []),
        ],
        ids=["none", "string", "int", "dict", "list"],
    )
    async def test_hget_custom_default_values(
        self, redis_client: FakeRedis, default: Any, expected: Any
    ) -> None:
        """Test that hget returns custom default for missing keys."""
        result = await safe_hget(redis_client, "nonexistent:key", "field", default=default)

        assert result == expected

    async def test_hget_wrong_type_returns_default(self, redis_client: FakeRedis) -> None:
        """Test that hget returns default when key is wrong type."""
        await redis_client.set("test:key", "string_value")

        result = await safe_hget(redis_client, "test:key", "field1", default="fallback")

        assert result == "fallback"

    async def test_hget_decodes_bytes_to_string(self, redis_client: FakeRedis) -> None:
        """Test that hget properly decodes bytes to string."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "utf8_value_with_special_chars_äöü"))

        result = await safe_hget(redis_client, "test:key", "field1")

        assert isinstance(result, str)
        assert result == "utf8_value_with_special_chars_äöü"


@pytest.mark.unit
@pytest.mark.asyncio
class TestSafeHgetall:
    """Tests for safe_hgetall() function."""

    async def test_hgetall_returns_all_fields(self, redis_client: FakeRedis) -> None:
        """Test that hgetall returns all hash fields."""
        await cast(Awaitable[int], redis_client.hset("test:key", mapping={"field1": "value1", "field2": "value2"}))

        result = await safe_hgetall(redis_client, "test:key")

        assert result == {"field1": "value1", "field2": "value2"}

    async def test_hgetall_nonexistent_key_returns_empty_dict(self, redis_client: FakeRedis) -> None:
        """Test that hgetall returns empty dict when key doesn't exist."""
        result = await safe_hgetall(redis_client, "nonexistent:key")

        assert result == {}

    async def test_hgetall_nonexistent_key_returns_custom_default(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that hgetall returns custom default when key doesn't exist."""
        default = {"status": "unknown"}

        result = await safe_hgetall(redis_client, "nonexistent:key", default=default)

        assert result == default

    async def test_hgetall_wrong_type_returns_default(self, redis_client: FakeRedis) -> None:
        """Test that hgetall returns default when key is wrong type."""
        await redis_client.set("test:key", "string_value")

        result = await safe_hgetall(redis_client, "test:key")

        assert result == {}

    async def test_hgetall_decodes_all_bytes(self, redis_client: FakeRedis) -> None:
        """Test that hgetall decodes both keys and values from bytes."""
        await cast(Awaitable[int], redis_client.hset("test:key", mapping={"field1": "value1"}))

        result = await safe_hgetall(redis_client, "test:key")

        assert all(isinstance(k, str) for k in result.keys())
        assert all(isinstance(v, str) for v in result.values())


@pytest.mark.unit
@pytest.mark.asyncio
class TestEnsureHashKey:
    """Tests for ensure_hash_key() function."""

    async def test_ensure_hash_creates_new_hash(self, redis_client: FakeRedis) -> None:
        """Test that ensure_hash_key creates a new hash when key doesn't exist."""
        result = await ensure_hash_key(redis_client, "test:key")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"
        created_at = await cast(Awaitable[bytes | None], redis_client.hget("test:key", "created_at"))
        assert created_at is not None

    async def test_ensure_hash_existing_hash_refreshes_ttl(self, redis_client: FakeRedis) -> None:
        """Test that ensure_hash_key refreshes TTL on existing hash."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field1", "value1"))
        await redis_client.expire("test:key", 30)

        result = await ensure_hash_key(redis_client, "test:key", expire_seconds=3600)

        assert result is True
        ttl = await redis_client.ttl("test:key")
        assert ttl > 30

    async def test_ensure_hash_wrong_type_recreates_as_hash(self, redis_client: FakeRedis) -> None:
        """Test that ensure_hash_key recreates key as hash when wrong type."""
        await redis_client.set("test:key", "string_value")

        result = await ensure_hash_key(redis_client, "test:key")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"

    @pytest.mark.parametrize(
        ("wrong_type_setup", "setup_args"),
        [
            ("set", ("test:key", "string_value")),
            ("lpush", ("test:key", "list_item")),
            ("sadd", ("test:key", "set_member")),
        ],
        ids=["string", "list", "set"],
    )
    async def test_ensure_hash_converts_various_wrong_types(
        self, redis_client: FakeRedis, wrong_type_setup: str, setup_args: tuple[str, str]
    ) -> None:
        """Test that ensure_hash_key handles various wrong types."""
        method = getattr(redis_client, wrong_type_setup)
        await method(*setup_args)

        result = await ensure_hash_key(redis_client, "test:key")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"

    async def test_ensure_hash_converts_zset(self, redis_client: FakeRedis) -> None:
        """Test that ensure_hash_key handles zset type."""
        await redis_client.zadd("test:key", {"member": 1.0})

        result = await ensure_hash_key(redis_client, "test:key")

        assert result is True
        key_type = await redis_client.type("test:key")
        assert key_type == b"hash"

    async def test_ensure_hash_sets_expiration(self, redis_client: FakeRedis) -> None:
        """Test that ensure_hash_key sets expiration."""
        await ensure_hash_key(redis_client, "test:key", expire_seconds=120)

        ttl = await redis_client.ttl("test:key")
        assert 0 < ttl <= 120


@pytest.mark.unit
@pytest.mark.asyncio
class TestCheckKeyType:
    """Tests for check_key_type() function."""

    @pytest.mark.parametrize(
        ("setup_method", "setup_args", "expected_type"),
        [
            ("hset", ("test:key", "field", "value"), "hash"),
            ("set", ("test:key", "value"), "string"),
            ("lpush", ("test:key", "item"), "list"),
            ("sadd", ("test:key", "member"), "set"),
        ],
        ids=["hash", "string", "list", "set"],
    )
    async def test_check_key_type_correct_type_returns_true(
        self,
        redis_client: FakeRedis,
        setup_method: str,
        setup_args: tuple[str, ...],
        expected_type: str,
    ) -> None:
        """Test that check_key_type returns True for correct type."""
        method = getattr(redis_client, setup_method)
        await method(*setup_args)

        is_correct, value = await check_key_type(redis_client, "test:key", expected_type)

        assert is_correct is True
        assert value is not None

    async def test_check_key_type_zset_returns_true(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns True for zset type."""
        await redis_client.zadd("test:key", {"member": 1.0})

        is_correct, value = await check_key_type(redis_client, "test:key", "zset")

        assert is_correct is True
        assert value is not None

    async def test_check_key_type_wrong_type_returns_false(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns False for wrong type."""
        await redis_client.set("test:key", "string_value")

        is_correct, value = await check_key_type(redis_client, "test:key", "hash")

        assert is_correct is False
        assert value is None

    async def test_check_key_type_nonexistent_returns_false_with_default(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that check_key_type returns False with default for nonexistent key."""
        default = {"status": "missing"}

        is_correct, value = await check_key_type(
            redis_client, "nonexistent:key", "hash", default_value=default
        )

        assert is_correct is False
        assert value == default

    async def test_check_key_type_delete_if_wrong_type(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type deletes key when delete_if_wrong_type=True."""
        await redis_client.set("test:key", "string_value")

        await check_key_type(redis_client, "test:key", "hash", delete_if_wrong_type=True)

        exists = await redis_client.exists("test:key")
        assert exists == 0

    async def test_check_key_type_wrong_type_with_return_default_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test check_key_type with return_default_if_wrong_type=False returns False.

        Note: The implementation catches TypeError internally, so it returns (False, default)
        rather than raising. This tests the actual behavior.
        """
        await redis_client.set("test:key", "string_value")

        is_correct, value = await check_key_type(
            redis_client, "test:key", "hash", return_default_if_wrong_type=False
        )

        assert is_correct is False
        assert value is None

    async def test_check_key_type_hash_returns_dict(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns dict for hash type."""
        await cast(Awaitable[int], redis_client.hset("test:key", mapping={"field1": "value1", "field2": "value2"}))

        is_correct, value = await check_key_type(redis_client, "test:key", "hash")

        assert is_correct is True
        assert value == {"field1": "value1", "field2": "value2"}

    async def test_check_key_type_string_returns_str(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns str for string type."""
        await redis_client.set("test:key", "my_value")

        is_correct, value = await check_key_type(redis_client, "test:key", "string")

        assert is_correct is True
        assert value == "my_value"

    async def test_check_key_type_list_returns_list(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns list for list type."""
        await cast(Awaitable[int], redis_client.rpush("test:key", "item1", "item2"))

        is_correct, value = await check_key_type(redis_client, "test:key", "list")

        assert is_correct is True
        assert value == ["item1", "item2"]

    async def test_check_key_type_set_returns_set(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type returns set for set type."""
        await cast(Awaitable[int], redis_client.sadd("test:key", "member1", "member2"))

        is_correct, value = await check_key_type(redis_client, "test:key", "set")

        assert is_correct is True
        assert value == {"member1", "member2"}

    async def test_check_key_type_case_insensitive(self, redis_client: FakeRedis) -> None:
        """Test that check_key_type is case insensitive."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field", "value"))

        is_correct_lower, _ = await check_key_type(redis_client, "test:key", "hash")
        is_correct_upper, _ = await check_key_type(redis_client, "test:key", "HASH")
        is_correct_mixed, _ = await check_key_type(redis_client, "test:key", "Hash")

        assert is_correct_lower is True
        assert is_correct_upper is True
        assert is_correct_mixed is True


@pytest.mark.unit
@pytest.mark.asyncio
class TestIsValidKeyType:
    """Tests for is_valid_key_type() function."""

    @pytest.mark.parametrize(
        ("setup_method", "setup_args", "expected_type", "expected_result"),
        [
            ("hset", ("test:key", "field", "value"), "hash", True),
            ("hset", ("test:key", "field", "value"), "string", False),
            ("set", ("test:key", "value"), "string", True),
            ("set", ("test:key", "value"), "hash", False),
            ("lpush", ("test:key", "item"), "list", True),
            ("lpush", ("test:key", "item"), "hash", False),
        ],
        ids=[
            "hash_is_hash",
            "hash_not_string",
            "string_is_string",
            "string_not_hash",
            "list_is_list",
            "list_not_hash",
        ],
    )
    async def test_is_valid_key_type_various_scenarios(
        self,
        redis_client: FakeRedis,
        setup_method: str,
        setup_args: tuple[str, ...],
        expected_type: str,
        expected_result: bool,
    ) -> None:
        """Test is_valid_key_type with various key types."""
        method = getattr(redis_client, setup_method)
        await method(*setup_args)

        result = await is_valid_key_type(redis_client, "test:key", expected_type)

        assert result is expected_result

    async def test_is_valid_key_type_nonexistent_returns_false(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that is_valid_key_type returns False for nonexistent key."""
        result = await is_valid_key_type(redis_client, "nonexistent:key", "hash")

        assert result is False

    async def test_is_valid_key_type_does_not_modify_key(self, redis_client: FakeRedis) -> None:
        """Test that is_valid_key_type does not modify the key."""
        await redis_client.set("test:key", "original_value")

        await is_valid_key_type(redis_client, "test:key", "hash")

        value = await redis_client.get("test:key")
        assert value == b"original_value"

    async def test_is_valid_key_type_case_insensitive(self, redis_client: FakeRedis) -> None:
        """Test that is_valid_key_type is case insensitive."""
        await cast(Awaitable[int], redis_client.hset("test:key", "field", "value"))

        assert await is_valid_key_type(redis_client, "test:key", "hash") is True
        assert await is_valid_key_type(redis_client, "test:key", "HASH") is True
        assert await is_valid_key_type(redis_client, "test:key", "Hash") is True


@pytest.mark.unit
@pytest.mark.asyncio
class TestUpdateTaskStatus:
    """Tests for update_task_status() function."""

    async def test_update_task_status_creates_hash(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status creates a new hash."""
        result = await update_task_status(redis_client, "task:123", "running")

        assert result is True
        key_type = await redis_client.type("task:123")
        assert key_type == b"hash"

    async def test_update_task_status_sets_status_field(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status sets the status field."""
        await update_task_status(redis_client, "task:123", "completed")

        status = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "status"))
        assert status == b"completed"

    @pytest.mark.parametrize(
        ("status", "expected_timestamp_field"),
        [
            ("running", "start_time"),
            ("completed", "end_time"),
            ("failed", "end_time"),
            ("timeout", "end_time"),
        ],
        ids=["running_start", "completed_end", "failed_end", "timeout_end"],
    )
    async def test_update_task_status_sets_appropriate_timestamp(
        self,
        redis_client: FakeRedis,
        status: str,
        expected_timestamp_field: str,
    ) -> None:
        """Test that update_task_status sets appropriate timestamp fields."""
        await update_task_status(redis_client, "task:123", status)

        timestamp = await cast(Awaitable[bytes | None], redis_client.hget("task:123", expected_timestamp_field))
        assert timestamp is not None
        assert float(timestamp.decode()) > 0

    async def test_update_task_status_with_progress(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores progress."""
        await update_task_status(redis_client, "task:123", "running", progress=50)

        progress = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "progress"))
        assert progress == b"50"

    async def test_update_task_status_with_task_name(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores task name."""
        await update_task_status(redis_client, "task:123", "running", task_name="process_data")

        name = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "name"))
        assert name == b"process_data"

    async def test_update_task_status_with_error_on_failed(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores error message on failed status."""
        await update_task_status(redis_client, "task:123", "failed", error="Connection timeout")

        error = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "error"))
        assert error == b"Connection timeout"

    async def test_update_task_status_error_ignored_on_non_failed(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that error is ignored when status is not 'failed'."""
        await update_task_status(
            redis_client, "task:123", "running", error="This should be ignored"
        )

        error = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "error"))
        assert error is None

    async def test_update_task_status_with_dict_result(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores dict result as JSON."""
        result_data = {"count": 10, "items": ["a", "b"]}
        await update_task_status(redis_client, "task:123", "completed", result=result_data)

        stored_result = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "result"))
        assert stored_result is not None
        assert json.loads(stored_result.decode()) == result_data

    async def test_update_task_status_with_list_result(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores list result as JSON."""
        result_data = [1, 2, 3, "four"]
        await update_task_status(redis_client, "task:123", "completed", result=result_data)

        stored_result = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "result"))
        assert stored_result is not None
        assert json.loads(stored_result.decode()) == result_data

    async def test_update_task_status_with_metadata(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status stores metadata fields."""
        metadata = {"user_id": "123", "project_id": "456"}
        await update_task_status(redis_client, "task:123", "running", metadata=metadata)

        user_id = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "user_id"))
        project_id = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "project_id"))
        assert user_id == b"123"
        assert project_id == b"456"

    async def test_update_task_status_metadata_skips_reserved_keys(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that metadata doesn't override reserved keys."""
        metadata = {"status": "hacked", "progress": "hacked", "custom": "allowed"}
        await update_task_status(redis_client, "task:123", "running", progress=50, metadata=metadata)

        status = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "status"))
        progress = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "progress"))
        custom = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "custom"))

        assert status == b"running"
        assert progress == b"50"
        assert custom == b"allowed"

    async def test_update_task_status_always_sets_updated_at(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that update_task_status always sets updated_at timestamp."""
        await update_task_status(redis_client, "task:123", "running")

        updated_at = await cast(Awaitable[bytes | None], redis_client.hget("task:123", "updated_at"))
        assert updated_at is not None
        assert float(updated_at.decode()) > 0

    async def test_update_task_status_wrong_type_recovers(self, redis_client: FakeRedis) -> None:
        """Test that update_task_status recovers from wrong key type."""
        await redis_client.set("task:123", "string_value")

        result = await update_task_status(redis_client, "task:123", "running")

        assert result is True
        key_type = await redis_client.type("task:123")
        assert key_type == b"hash"


@pytest.mark.unit
@pytest.mark.asyncio
class TestGetArqJobStatus:
    """Tests for get_arq_job_status() function."""

    async def test_get_arq_job_status_nonexistent_returns_default(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status returns default for nonexistent job."""
        result = await get_arq_job_status(redis_client, "nonexistent_job_id")

        assert result == {"status": "unknown"}

    async def test_get_arq_job_status_custom_default(self, redis_client: FakeRedis) -> None:
        """Test that get_arq_job_status returns custom default."""
        custom_default = {"status": "not_found", "error": "Job missing"}

        result = await get_arq_job_status(
            redis_client, "nonexistent_job_id", default_value=custom_default
        )

        assert result == custom_default

    async def test_get_arq_job_status_hash_type_returns_all_fields(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status returns all fields for hash type."""
        await cast(
            Awaitable[int],
            redis_client.hset(
                "arq:job:job123",
                mapping={
                    "status": "completed",
                    "result": "success",
                    "started_at": "1234567890",
                },
            ),
        )

        result = await get_arq_job_status(redis_client, "job123")

        assert result == {
            "status": "completed",
            "result": "success",
            "started_at": "1234567890",
        }

    async def test_get_arq_job_status_string_type_json(self, redis_client: FakeRedis) -> None:
        """Test that get_arq_job_status parses JSON string."""
        json_data = json.dumps({"status": "running", "progress": 50})
        await redis_client.set("arq:job:job123", json_data)

        result = await get_arq_job_status(redis_client, "job123")

        assert result == {"status": "running", "progress": 50}

    async def test_get_arq_job_status_string_type_plain_text(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status handles plain text string."""
        await redis_client.set("arq:job:job123", "completed")

        result = await get_arq_job_status(redis_client, "job123")

        assert result == {"status": "completed"}

    async def test_get_arq_job_status_string_type_pickle(self, redis_client: FakeRedis) -> None:
        """Test that get_arq_job_status handles pickle-serialized data."""
        pickle_data = b"\x80\x04\x95\x0c\x00\x00\x00\x00\x00\x00\x00some_data"
        await redis_client.set("arq:job:job123", pickle_data)

        result = await get_arq_job_status(redis_client, "job123")

        assert result["status"] == "serialized"
        assert result["data_type"] == "binary"
        assert result["format"] == "pickle"

    async def test_get_arq_job_status_decodes_bytes_keys_and_values(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status decodes bytes to strings."""
        await cast(
            Awaitable[int],
            redis_client.hset(
                "arq:job:job123",
                mapping={
                    "field1": "value1",
                    "field2": "value2",
                },
            ),
        )

        result = await get_arq_job_status(redis_client, "job123")

        assert result == {"field1": "value1", "field2": "value2"}

    async def test_get_arq_job_status_unknown_type_returns_default(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status returns default for unknown type."""
        await cast(Awaitable[int], redis_client.lpush("arq:job:job123", "item1"))

        result = await get_arq_job_status(redis_client, "job123")

        assert result == {"status": "unknown"}

    async def test_get_arq_job_status_constructs_correct_key(
        self, redis_client: FakeRedis
    ) -> None:
        """Test that get_arq_job_status uses correct key format."""
        await cast(Awaitable[int], redis_client.hset("arq:job:my_special_job_id", "status", "pending"))

        result = await get_arq_job_status(redis_client, "my_special_job_id")

        assert result == {"status": "pending"}
