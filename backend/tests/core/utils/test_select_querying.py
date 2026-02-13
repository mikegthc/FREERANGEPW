"""Tests for select_querying utility functions.

This module tests dynamic filter and ordering utilities for SQLAlchemy Select statements:
- _coerce_value: Type coercion from string to Python types
- _column_map: SQLAlchemy column mapping extraction
- _alias_lookup: Alias name resolution
- apply_filters_select: Filter application with various operators
- apply_ordering_select: ORDER BY clause application
- make_alias_map: Pydantic-to-SQLAlchemy alias mapping
"""

from datetime import datetime
from typing import cast

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.utils.select_querying import (
    ScalarElem,
    _alias_lookup,
    _coerce_value,
    _column_map,
    apply_filters_select,
    apply_ordering_select,
)
from src.app.models.enums import LanguageEnum, PageStatus, PageType
from src.app.models.seo import Brief, BriefKeyword
from src.app.models.tenant import Tenant
from src.app.models.tracked_page import TrackedPage
from tests.factories.tracked_page import TrackedPageFactory

# =============================================================================
# Unit Tests: _coerce_value
# =============================================================================


@pytest.mark.unit
class TestCoerceValue:
    """Tests for _coerce_value() type coercion function."""

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("123", 123),
            ("0", 0),
            ("-456", -456),
            ("999999999", 999999999),
        ],
        ids=["positive_int", "zero", "negative_int", "large_int"],
    )
    def test_coerce_integer_column(self, raw_value: str, expected: int) -> None:
        """Test integer coercion from string."""
        col = cast(ScalarElem, TrackedPage.id)
        result = _coerce_value(raw_value, col)
        assert result == expected
        assert isinstance(result, int)

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("true", True),
            ("True", True),
            ("TRUE", True),
            ("1", True),
            ("yes", True),
            ("Yes", True),
            ("y", True),
            ("on", True),
            ("t", True),
        ],
        ids=["true_lower", "true_title", "true_upper", "one", "yes_lower", "yes_title", "y", "on", "t"],
    )
    def test_coerce_boolean_truthy_values(self, raw_value: str, expected: bool) -> None:
        """Test boolean coercion for truthy string representations."""
        col = cast(ScalarElem, TrackedPage.is_deleted)
        result = _coerce_value(raw_value, col)
        assert result is expected
        assert isinstance(result, bool)

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("false", False),
            ("False", False),
            ("0", False),
            ("no", False),
            ("n", False),
            ("off", False),
            ("anything_else", False),
            ("", False),
        ],
        ids=["false_lower", "false_title", "zero", "no", "n", "off", "random_string", "empty"],
    )
    def test_coerce_boolean_falsy_values(self, raw_value: str, expected: bool) -> None:
        """Test boolean coercion for falsy string representations."""
        col = cast(ScalarElem, TrackedPage.is_deleted)
        result = _coerce_value(raw_value, col)
        assert result is expected
        assert isinstance(result, bool)

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("1.5", 1.5),
            ("0.0", 0.0),
            ("-3.14", -3.14),
            ("100", 100.0),
            ("0.001", 0.001),
        ],
        ids=["positive_float", "zero", "negative", "integer_as_float", "small_decimal"],
    )
    def test_coerce_float_column(self, raw_value: str, expected: float) -> None:
        """Test float coercion from string."""
        col = cast(ScalarElem, BriefKeyword.score)
        result = _coerce_value(raw_value, col)
        assert result == expected
        assert isinstance(result, float)

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("2024-01-15T10:30:00", datetime(2024, 1, 15, 10, 30, 0)),
            ("2024-12-31T23:59:59", datetime(2024, 12, 31, 23, 59, 59)),
            ("2024-01-01T00:00:00", datetime(2024, 1, 1, 0, 0, 0)),
        ],
        ids=["standard_datetime", "end_of_year", "start_of_day"],
    )
    def test_coerce_datetime_column(self, raw_value: str, expected: datetime) -> None:
        """Test datetime coercion from ISO format strings."""
        col = cast(ScalarElem, Brief.started_at)
        result = _coerce_value(raw_value, col)
        assert result == expected
        assert isinstance(result, datetime)

    def test_coerce_datetime_with_z_suffix(self) -> None:
        """Test datetime coercion with Z (UTC) suffix."""
        col = cast(ScalarElem, Brief.started_at)
        result = _coerce_value("2024-01-15T10:30:00Z", col)
        assert isinstance(result, datetime)
        assert result.tzinfo is not None

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("DE", LanguageEnum.DE),
            ("de", LanguageEnum.DE),
            ("EN", LanguageEnum.EN),
            ("en", LanguageEnum.EN),
            ("CS", LanguageEnum.CS),
            ("cs", LanguageEnum.CS),
        ],
        ids=["de_name", "de_value", "en_name", "en_value", "cs_name", "cs_value"],
    )
    def test_coerce_enum_language(self, raw_value: str, expected: LanguageEnum) -> None:
        """Test enum coercion for LanguageEnum by name and value."""
        col = cast(ScalarElem, TrackedPage.language)
        result = _coerce_value(raw_value, col)
        assert result == expected
        assert isinstance(result, LanguageEnum)

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("ACTIVE", PageStatus.ACTIVE),
            ("INACTIVE", PageStatus.INACTIVE),
            ("ARCHIVED", PageStatus.ARCHIVED),
            ("DRAFT", PageStatus.DRAFT),
        ],
        ids=["active", "inactive", "archived", "draft"],
    )
    def test_coerce_enum_page_status(self, raw_value: str, expected: PageStatus) -> None:
        """Test enum coercion for PageStatus enum."""
        col = cast(ScalarElem, TrackedPage.status)
        result = _coerce_value(raw_value, col)
        assert result == expected

    @pytest.mark.parametrize(
        ("raw_value", "expected"),
        [
            ("PRODUCT", PageType.PRODUCT),
            ("ARTICLE", PageType.ARTICLE),
            ("LANDING", PageType.LANDING),
            ("CATEGORY", PageType.CATEGORY),
            ("BLOG", PageType.BLOG),
        ],
        ids=["product", "article", "landing", "category", "blog"],
    )
    def test_coerce_enum_page_type(self, raw_value: str, expected: PageType) -> None:
        """Test enum coercion for PageType enum."""
        col = cast(ScalarElem, TrackedPage.page_type)
        result = _coerce_value(raw_value, col)
        assert result == expected

    def test_coerce_enum_invalid_value_raises_http_422(self) -> None:
        """Test that invalid enum value raises HTTPException 422."""
        col = cast(ScalarElem, TrackedPage.language)
        with pytest.raises(HTTPException) as exc_info:
            _coerce_value("INVALID", col)

        assert exc_info.value.status_code == 422
        assert "Invalid value 'INVALID'" in exc_info.value.detail
        assert "allowed:" in exc_info.value.detail

    def test_coerce_string_column_passthrough(self) -> None:
        """Test string columns pass through without modification."""
        col = cast(ScalarElem, TrackedPage.main_url)
        result = _coerce_value("https://example.com", col)
        assert result == "https://example.com"
        assert isinstance(result, str)

    def test_coerce_string_preserves_special_characters(self) -> None:
        """Test string coercion preserves special characters."""
        col = cast(ScalarElem, TrackedPage.title)
        test_value = "Test <Title> with & special 'chars'"
        result = _coerce_value(test_value, col)
        assert result == test_value


# =============================================================================
# Unit Tests: _column_map
# =============================================================================


@pytest.mark.unit
class TestColumnMap:
    """Tests for _column_map() SQLAlchemy column extraction."""

    def test_column_map_returns_all_columns(self) -> None:
        """Test that _column_map returns all model columns."""
        result = _column_map(TrackedPage)

        expected_columns = {
            "id",
            "tenant_id",
            "document_id",
            "main_url",
            "language",
            "page_type",
            "status",
            "kpi_data",
            "title",
            "description",
            "is_deleted",
            "ai_insights",
            "created_at",
            "updated_at",
        }
        assert expected_columns <= set(result.keys())

    def test_column_map_values_are_column_elements(self) -> None:
        """Test that _column_map values are SQLAlchemy column elements."""
        result = _column_map(TrackedPage)

        assert result["id"] is TrackedPage.id
        assert result["main_url"] is TrackedPage.main_url
        assert result["language"] is TrackedPage.language

    def test_column_map_different_model(self) -> None:
        """Test _column_map works with different models."""
        result = _column_map(Brief)

        assert "id" in result
        assert "country" in result
        assert "language" in result
        assert "priority" in result


# =============================================================================
# Unit Tests: _alias_lookup
# =============================================================================


@pytest.mark.unit
class TestAliasLookup:
    """Tests for _alias_lookup() alias resolution."""

    def test_alias_lookup_with_matching_alias(self) -> None:
        """Test that alias is resolved to real column name."""
        alias_map = {"url": "main_url", "lang": "language"}
        result = _alias_lookup("url", alias_map)
        assert result == "main_url"

    def test_alias_lookup_no_matching_alias(self) -> None:
        """Test that unmatched name passes through unchanged."""
        alias_map = {"url": "main_url"}
        result = _alias_lookup("title", alias_map)
        assert result == "title"

    def test_alias_lookup_none_alias_map(self) -> None:
        """Test that None alias_map returns name unchanged."""
        result = _alias_lookup("any_field", None)
        assert result == "any_field"

    def test_alias_lookup_empty_alias_map(self) -> None:
        """Test that empty alias_map returns name unchanged."""
        result = _alias_lookup("field_name", {})
        assert result == "field_name"


# =============================================================================
# Integration Tests: apply_filters_select - Binary Operators
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyFiltersSelectBinaryOperators:
    """Tests for apply_filters_select() binary comparison operators."""

    async def test_filter_eq_string_column(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test eq operator on string column."""
        page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/target",
            document=None,
        )
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"main_url": "https://example.com/target"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].main_url == "https://example.com/target"

    async def test_filter_eq_enum_column(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test eq operator on enum column."""
        page = TrackedPageFactory.build(
            tenant=test_tenant,
            language=LanguageEnum.EN,
            document=None,
        )
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"language": "EN"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].language == LanguageEnum.EN

    async def test_filter_ne_excludes_matching(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ne operator excludes matching records."""
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            status=PageStatus.ACTIVE,
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=test_tenant,
            status=PageStatus.INACTIVE,
            document=None,
        )
        db_session.add_all([page1, page2])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"status__ne": "ACTIVE"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].status == PageStatus.INACTIVE

    async def test_filter_lt_integer_column(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test lt operator on integer column."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"id__lt": str(page.id + 1)}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) >= 1
        assert all(p.id < page.id + 1 for p in pages)

    async def test_filter_gt_integer_column(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test gt operator on integer column."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"id__gt": str(page.id - 1)}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) >= 1
        assert all(p.id > page.id - 1 for p in pages)

    async def test_filter_lte_gte_combined_range(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test combining lte and gte operators for range queries."""
        pages_data = []
        for i in range(5):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                main_url=f"https://example.com/page-{i}",
                document=None,
            )
            db_session.add(page)
            pages_data.append(page)
        await db_session.commit()

        for p in pages_data:
            await db_session.refresh(p)

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {
            "id__gte": str(pages_data[1].id),
            "id__lte": str(pages_data[3].id),
        }
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 3


# =============================================================================
# Integration Tests: apply_filters_select - Multi-Value Operators
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyFiltersSelectMultiValueOperators:
    """Tests for apply_filters_select() multi-value operators (in, notin)."""

    async def test_filter_in_operator(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test in operator with comma-separated values."""
        page1 = TrackedPageFactory.build(tenant=test_tenant, language=LanguageEnum.DE, document=None)
        page2 = TrackedPageFactory.build(tenant=test_tenant, language=LanguageEnum.EN, document=None)
        page3 = TrackedPageFactory.build(tenant=test_tenant, language=LanguageEnum.FR, document=None)
        db_session.add_all([page1, page2, page3])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"language__in": "DE,EN"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 2
        languages = {p.language for p in pages}
        assert languages == {LanguageEnum.DE, LanguageEnum.EN}

    async def test_filter_notin_operator(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test notin operator excludes specified values."""
        page1 = TrackedPageFactory.build(tenant=test_tenant, status=PageStatus.ACTIVE, document=None)
        page2 = TrackedPageFactory.build(tenant=test_tenant, status=PageStatus.INACTIVE, document=None)
        page3 = TrackedPageFactory.build(tenant=test_tenant, status=PageStatus.ARCHIVED, document=None)
        db_session.add_all([page1, page2, page3])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"status__notin": "ACTIVE,INACTIVE"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].status == PageStatus.ARCHIVED


# =============================================================================
# Integration Tests: apply_filters_select - String Operators
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyFiltersSelectStringOperators:
    """Tests for apply_filters_select() string matching operators (like, ilike)."""

    async def test_filter_ilike_case_insensitive(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ilike operator performs case-insensitive matching."""
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            title="Test Page Title",
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=test_tenant,
            title="Another Page",
            document=None,
        )
        db_session.add_all([page1, page2])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"title__ilike": "test"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert "Test" in pages[0].title  # type: ignore[operator]

    async def test_filter_like_exact_pattern(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test like operator with exact pattern (no auto-wildcards)."""
        page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/path/page",
            document=None,
        )
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"main_url__like": "%example.com%"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1

    async def test_filter_like_on_enum_raises_http_422(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that like/ilike on enum columns raises HTTPException 422."""
        stmt = select(TrackedPage)
        params: dict[str, str] = {"language__ilike": "DE"}

        with pytest.raises(HTTPException) as exc_info:
            apply_filters_select(stmt, TrackedPage, params)

        assert exc_info.value.status_code == 422
        assert "not supported for enum" in exc_info.value.detail


# =============================================================================
# Integration Tests: apply_filters_select - Null Operator
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyFiltersSelectNullOperator:
    """Tests for apply_filters_select() null check operator (isnull)."""

    async def test_filter_isnull_true_finds_nulls(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test isnull=true finds records with NULL values."""
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            title=None,
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=test_tenant,
            title="Has Title",
            document=None,
        )
        db_session.add_all([page1, page2])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"title__isnull": "true"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].title is None

    async def test_filter_isnull_false_excludes_nulls(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test isnull=false excludes records with NULL values."""
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            description=None,
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=test_tenant,
            description="Has Description",
            document=None,
        )
        db_session.add_all([page1, page2])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"description__isnull": "false"}
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1
        assert pages[0].description is not None


# =============================================================================
# Integration Tests: apply_filters_select - Edge Cases
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyFiltersSelectEdgeCases:
    """Tests for apply_filters_select() edge cases and special handling."""

    async def test_filter_unknown_field_ignored(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that unknown filter fields are ignored."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {"nonexistent_field": "value", "main_url": page.main_url}

        # Should not raise, unknown field is ignored
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1

    async def test_filter_reserved_keys_skipped(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that reserved keys are skipped without error."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        params: dict[str, str] = {
            "order_by": "-created_at",
            "limit": "10",
            "skip": "0",
            "offset": "0",
            "page": "1",
            "size": "10",
            "tenant_id": str(test_tenant.id),
            "search": "query",
        }

        # Should not raise or filter on reserved keys
        filtered = apply_filters_select(stmt, TrackedPage, params)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) >= 1

    async def test_filter_empty_params_returns_unmodified(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that empty params returns statement unchanged."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        filtered = apply_filters_select(stmt, TrackedPage, {})

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) >= 1

    async def test_filter_with_alias_map(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that alias_map resolves parameter aliases to column names."""
        page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://aliased.example.com",
            document=None,
        )
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        alias_map = {"url": "main_url"}
        params: dict[str, str] = {"url": "https://aliased.example.com"}

        filtered = apply_filters_select(stmt, TrackedPage, params, alias_map=alias_map)

        result = await db_session.execute(filtered)
        pages = result.scalars().all()

        assert len(pages) == 1

    async def test_filter_invalid_enum_raises_http_422(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that invalid enum values raise HTTPException 422."""
        stmt = select(TrackedPage)
        params: dict[str, str] = {"language": "INVALID_LANGUAGE"}

        with pytest.raises(HTTPException) as exc_info:
            apply_filters_select(stmt, TrackedPage, params)

        assert exc_info.value.status_code == 422
        assert "Invalid value" in exc_info.value.detail


# =============================================================================
# Integration Tests: apply_ordering_select
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestApplyOrderingSelect:
    """Tests for apply_ordering_select() ORDER BY functionality."""

    async def test_ordering_ascending_default(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ascending order (default, no prefix)."""
        for i in range(3):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                title=f"Page {chr(65 + (2 - i))}",  # C, B, A
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, "title")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        titles = [p.title for p in result_pages]
        assert titles == sorted(titles)

    async def test_ordering_ascending_plus_prefix(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ascending order with + prefix."""
        for i in range(3):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                title=f"Page {2 - i}",
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, "+title")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        titles = [p.title for p in result_pages]
        assert titles == sorted(titles)

    async def test_ordering_descending_minus_prefix(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test descending order with - prefix."""
        for i in range(3):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                title=f"Page {i}",
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, "-title")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        titles = [p.title for p in result_pages]
        assert titles == sorted(titles, reverse=True)

    async def test_ordering_multiple_columns(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ordering by multiple columns."""
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            status=PageStatus.ACTIVE,
            title="B Title",
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=test_tenant,
            status=PageStatus.ACTIVE,
            title="A Title",
            document=None,
        )
        page3 = TrackedPageFactory.build(
            tenant=test_tenant,
            status=PageStatus.INACTIVE,
            title="C Title",
            document=None,
        )
        db_session.add_all([page1, page2, page3])
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, "status,title")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        # First by status (ACTIVE before INACTIVE alphabetically), then by title
        assert result_pages[0].status == PageStatus.ACTIVE
        assert result_pages[0].title == "A Title"
        assert result_pages[1].title == "B Title"
        assert result_pages[2].status == PageStatus.INACTIVE

    async def test_ordering_unknown_column_ignored(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that unknown columns in order_by are silently ignored."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        # Should not raise, just ignore unknown column
        ordered = apply_ordering_select(stmt, TrackedPage, "unknown_column,title")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        assert len(result_pages) >= 1

    async def test_ordering_none_returns_unmodified(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test that None order_by returns statement unchanged."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, None)

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        assert len(result_pages) >= 1

    async def test_ordering_empty_string_returns_unmodified(
        self, db_session: AsyncSession, test_tenant: Tenant
    ) -> None:
        """Test that empty order_by returns statement unchanged."""
        page = TrackedPageFactory.build(tenant=test_tenant, document=None)
        db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        ordered = apply_ordering_select(stmt, TrackedPage, "")

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        assert len(result_pages) >= 1

    async def test_ordering_with_alias_map(self, db_session: AsyncSession, test_tenant: Tenant) -> None:
        """Test ordering with alias resolution."""
        for i in range(3):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                main_url=f"https://example{2 - i}.com",
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        stmt = select(TrackedPage).where(TrackedPage.tenant_id == test_tenant.id)
        alias_map = {"url": "main_url"}
        ordered = apply_ordering_select(stmt, TrackedPage, "url", alias_map=alias_map)

        result = await db_session.execute(ordered)
        result_pages = result.scalars().all()

        urls = [p.main_url for p in result_pages]
        assert urls == sorted(urls)
