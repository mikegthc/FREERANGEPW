"""Tests for SerpQueryCRUD and SerpEntryCRUD operations.

This module tests the SERP repository layer including:
- SerpQueryCRUD: create_with_owner, get_by_document, get_latest_entries_by_document,
  get_by_query_text, get_historical_data, get_by_keyword, get_latest_by_keyword
- SerpEntryCRUD: create_with_owner, get_multi_by_ids, get_by_query, get_by_domain,
  get_competitor_analysis, _calculate_visibility_score
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.serp import crud_serp_entries, crud_serp_queries
from src.app.models.seo import Brief, BriefKeyword, Keyword
from src.app.models.serp import CompetitorPage, SerpEntry, SerpQuery
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.schemas.serp import SerpEntryCreate, SerpEntryUpdate, SerpQueryCreate, SerpQueryUpdate
from tests.factories.seo import BriefFactory, BriefKeywordFactory, KeywordFactory
from tests.factories.serp import SerpEntryFactory, SerpQueryFactory
from tests.factories.user import TenantFactory, UserFactory

# =============================================================================
# SerpQueryCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDBasicOperations:
    """Tests for SerpQueryCRUD basic CRUD operations (inherited from BaseCRUD)."""

    async def test_get_serp_query_by_id(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test retrieving a SERP query by ID."""
        retrieved = await crud_serp_queries.get(db_session, id=test_serp_query.id)

        assert retrieved is not None
        assert retrieved.id == test_serp_query.id
        assert retrieved.query == test_serp_query.query

    async def test_get_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that getting a non-existent SERP query returns None."""
        result = await crud_serp_queries.get(db_session, id=0)

        assert result is None

    async def test_get_multi_returns_list(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test get_multi returns list of queries."""
        # Create multiple SERP queries
        for i in range(3):
            query = SerpQueryFactory.build(
                document=test_brief,
                query=f"query {i}",
            )
            db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_multi(db_session, limit=10)

        assert len(results) == 3

    async def test_update_serp_query(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test updating a SERP query."""
        update_data = SerpQueryUpdate(
            query="updated query text",
            brief_id=test_serp_query.document_id,
            location=test_serp_query.location,
            language=test_serp_query.language,
            device="mobile",
        )

        updated = await crud_serp_queries.update(
            db_session, db_obj=test_serp_query, obj_in=update_data
        )

        assert updated.device == "mobile"
        assert updated.id == test_serp_query.id

    async def test_delete_serp_query_soft(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test soft deleting a SERP query."""
        await crud_serp_queries.delete(db_session, id=test_serp_query.id)

        # Refresh to get updated state
        await db_session.refresh(test_serp_query)

        # Query should be soft deleted
        assert test_serp_query.is_deleted is True

    async def test_exists_returns_true(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test exists returns True for existing query."""
        result = await crud_serp_queries.exists(db_session, test_serp_query.id)

        assert result is True

    async def test_exists_returns_false_for_nonexistent(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test exists returns False for non-existent query."""
        result = await crud_serp_queries.exists(db_session, 0)

        assert result is False

    async def test_count_returns_correct_count(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test count method returns correct count."""

        # Create 2 more queries
        for i in range(2):
            query = SerpQueryFactory.build(document=test_brief, query=f"count test {i}")
            db_session.add(query)
        await db_session.commit()

        new_count = await crud_serp_queries.count(db_session)

        assert new_count == 2


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetByDocument:
    """Tests for SerpQueryCRUD.get_by_document() method."""

    async def test_get_by_document_returns_queries(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test returns queries for valid document_id."""
        # Create multiple queries for the document
        for i in range(3):
            query = SerpQueryFactory.build(
                document=test_brief,
                query=f"doc query {i}",
            )
            db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_document(
            db_session, document_id=test_brief.id
        )

        assert len(results) == 3
        assert all(q.document_id == test_brief.id for q in results)

    async def test_get_by_document_eager_loads_entries(
        self,
        db_session: AsyncSession,
        test_serp_query_with_entries: SerpQuery,
    ) -> None:
        """Test that serp_entries relationship is eager loaded."""
        results = await crud_serp_queries.get_by_document(
            db_session, document_id=test_serp_query_with_entries.document_id
        )

        assert len(results) >= 1
        # Access serp_entries without triggering lazy load
        for query in results:
            assert query.serp_entries is not None
            if query.id == test_serp_query_with_entries.id:
                assert len(query.serp_entries) == 10

    async def test_get_by_document_ordered_by_created_at_desc(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test results are ordered by created_at descending (newest first)."""
        # Create queries with different timestamps
        query1 = SerpQueryFactory.build(document=test_brief, query="older query")
        query1.created_at = datetime.now(UTC) - timedelta(days=2)
        db_session.add(query1)

        query2 = SerpQueryFactory.build(document=test_brief, query="newer query")
        query2.created_at = datetime.now(UTC) - timedelta(days=1)
        db_session.add(query2)

        query3 = SerpQueryFactory.build(document=test_brief, query="newest query")
        query3.created_at = datetime.now(UTC)
        db_session.add(query3)

        await db_session.commit()

        results = await crud_serp_queries.get_by_document(
            db_session, document_id=test_brief.id
        )

        # Verify ordering (newest first)
        assert results[0].query == "newest query"
        assert results[1].query == "newer query"
        assert results[2].query == "older query"

    async def test_get_by_document_pagination_skip(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test skip parameter works correctly."""
        for i in range(5):
            query = SerpQueryFactory.build(document=test_brief, query=f"skip test {i}")
            db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_document(
            db_session, document_id=test_brief.id, skip=2
        )

        assert len(results) == 3

    async def test_get_by_document_pagination_limit(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test limit parameter works correctly."""
        for i in range(5):
            query = SerpQueryFactory.build(document=test_brief, query=f"limit test {i}")
            db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_document(
            db_session, document_id=test_brief.id, limit=2
        )

        assert len(results) == 2

    async def test_get_by_document_empty_returns_empty_list(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test returns empty list when no queries exist for document."""
        # Create a new brief without any queries
        tenant = TenantFactory.build()
        db_session.add(tenant)
        user = UserFactory.build()
        db_session.add(user)
        await db_session.commit()

        empty_brief = BriefFactory.build(tenant=tenant, created_by=user)
        db_session.add(empty_brief)
        await db_session.commit()

        results = await crud_serp_queries.get_by_document(
            db_session, document_id=empty_brief.id
        )

        assert results == []

    async def test_get_by_document_nonexistent_document(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test returns empty list for non-existent document_id."""
        results = await crud_serp_queries.get_by_document(
            db_session, document_id=99999
        )

        assert results == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetLatestEntriesByDocument:
    """Tests for SerpQueryCRUD.get_latest_entries_by_document() method."""

    async def test_get_latest_entries_returns_entries(
        self,
        db_session: AsyncSession,
        test_serp_query_with_entries: SerpQuery,
    ) -> None:
        """Test returns entries from latest query."""
        results = await crud_serp_queries.get_latest_entries_by_document(
            db_session, document_id=test_serp_query_with_entries.document_id
        )

        assert len(results) == 10

    async def test_get_latest_entries_ordered_by_rank(
        self,
        db_session: AsyncSession,
        test_serp_query_with_entries: SerpQuery,
    ) -> None:
        """Test entries are ordered by rank ascending."""
        results = await crud_serp_queries.get_latest_entries_by_document(
            db_session, document_id=test_serp_query_with_entries.document_id
        )

        ranks = [entry.rank for entry in results]
        assert ranks == sorted(ranks)

    async def test_get_latest_entries_pagination(
        self,
        db_session: AsyncSession,
        test_serp_query_with_entries: SerpQuery,
    ) -> None:
        """Test skip and limit work correctly."""
        results = await crud_serp_queries.get_latest_entries_by_document(
            db_session,
            document_id=test_serp_query_with_entries.document_id,
            skip=2,
            limit=3,
        )

        assert len(results) == 3
        # Should start at rank 3 (after skipping 2)
        assert results[0].rank == 3

    async def test_get_latest_entries_no_queries_returns_empty(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test returns empty list when no queries exist."""
        empty_brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(empty_brief)
        await db_session.commit()

        results = await crud_serp_queries.get_latest_entries_by_document(
            db_session, document_id=empty_brief.id
        )

        assert results == []

    async def test_get_latest_entries_multiple_queries_uses_latest(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test only returns entries from most recent query."""
        # Create older query with entries
        older_query = SerpQueryFactory.build(document=test_brief, query="older")
        older_query.created_at = datetime.now(UTC) - timedelta(days=1)
        db_session.add(older_query)
        await db_session.commit()
        await db_session.refresh(older_query)

        old_entry = SerpEntryFactory.build(
            serp_query=older_query,
            rank=1,
            url="https://old.com",
            domain="old.com",
            competitor_page=None,
        )
        db_session.add(old_entry)

        # Create newer query with entries
        newer_query = SerpQueryFactory.build(document=test_brief, query="newer")
        newer_query.created_at = datetime.now(UTC)
        db_session.add(newer_query)
        await db_session.commit()
        await db_session.refresh(newer_query)

        new_entry = SerpEntryFactory.build(
            serp_query=newer_query,
            rank=1,
            url="https://new.com",
            domain="new.com",
            competitor_page=None,
        )
        db_session.add(new_entry)
        await db_session.commit()

        results = await crud_serp_queries.get_latest_entries_by_document(
            db_session, document_id=test_brief.id
        )

        # Should only return entry from newer query
        assert len(results) == 1
        assert results[0].domain == "new.com"


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetByQueryText:
    """Tests for SerpQueryCRUD.get_by_query_text() method."""

    async def test_get_by_query_text_returns_matching(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test returns queries matching exact text."""
        query = SerpQueryFactory.build(
            document=test_brief,
            query="specific search term",
        )
        db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_query_text(
            db_session, query_text="specific search term"
        )

        assert len(results) >= 1
        assert all(q.query == "specific search term" for q in results)

    async def test_get_by_query_text_eager_loads_entries(
        self,
        db_session: AsyncSession,
        test_serp_query_with_entries: SerpQuery,
    ) -> None:
        """Test serp_entries are eager loaded."""
        results = await crud_serp_queries.get_by_query_text(
            db_session, query_text=test_serp_query_with_entries.query
        )

        assert len(results) >= 1
        for query in results:
            # Access without lazy load
            assert query.serp_entries is not None

    async def test_get_by_query_text_ordered_by_created_at_desc(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test results ordered by created_at descending."""
        common_query = "shared query text"

        query1 = SerpQueryFactory.build(document=test_brief, query=common_query)
        query1.created_at = datetime.now(UTC) - timedelta(days=1)
        db_session.add(query1)

        query2 = SerpQueryFactory.build(document=test_brief, query=common_query)
        query2.created_at = datetime.now(UTC)
        db_session.add(query2)
        await db_session.commit()

        results = await crud_serp_queries.get_by_query_text(
            db_session, query_text=common_query
        )

        assert len(results) >= 2
        # First result should be newer
        assert results[0].created_at >= results[1].created_at

    async def test_get_by_query_text_pagination(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test skip and limit work correctly."""
        paginated_query = "paginated query"
        for _ in range(5):
            query = SerpQueryFactory.build(document=test_brief, query=paginated_query)
            db_session.add(query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_query_text(
            db_session, query_text=paginated_query, skip=1, limit=2
        )

        assert len(results) == 2

    async def test_get_by_query_text_no_match_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test non-matching text returns empty list."""
        results = await crud_serp_queries.get_by_query_text(
            db_session, query_text="nonexistent query text xyz123"
        )

        assert results == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetHistoricalData:
    """Tests for SerpQueryCRUD.get_historical_data() method."""

    async def test_get_historical_data_returns_dict_structure(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test returns dict with expected keys."""
        result = await crud_serp_queries.get_historical_data(
            db_session, query_text=test_serp_query.query
        )

        assert isinstance(result, dict)
        assert "query" in result
        assert "timeframe" in result
        assert "data_points" in result
        assert "trends" in result
        assert "competitor_analysis" in result

    async def test_get_historical_data_with_timeframe(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test different timeframe values work."""
        for timeframe in ["1d", "1w", "1m", "3m", "6m", "1y"]:
            result = await crud_serp_queries.get_historical_data(
                db_session, query_text=test_serp_query.query, timeframe=timeframe
            )

            assert result["timeframe"] == timeframe

    async def test_get_historical_data_no_data_returns_empty_lists(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test no data returns empty data_points."""
        result = await crud_serp_queries.get_historical_data(
            db_session, query_text="nonexistent historical query"
        )

        assert result["data_points"] == []

    async def test_get_historical_data_includes_query_text(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test response includes original query text."""
        result = await crud_serp_queries.get_historical_data(
            db_session, query_text=test_serp_query.query
        )

        assert result["query"] == test_serp_query.query


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetByKeyword:
    """Tests for SerpQueryCRUD.get_by_keyword() method (complex join)."""

    async def test_get_by_keyword_returns_queries(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_keyword_and_serp: tuple[
            Brief, BriefKeyword, Keyword, SerpQuery
        ],
    ) -> None:
        """Test returns queries for briefs with matching primary keyword."""
        _, _, keyword, serp_query = (
            test_brief_with_primary_keyword_and_serp
        )

        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=keyword.id
        )

        assert len(results) >= 1
        query_ids = [q.id for q in results]
        assert serp_query.id in query_ids

    async def test_get_by_keyword_only_primary_keywords(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test only matches BriefKeywords with is_primary=True."""
        # Create keyword with is_primary=False
        secondary_keyword = KeywordFactory.build(keyword_text="secondary kw")
        db_session.add(secondary_keyword)
        await db_session.commit()
        await db_session.refresh(secondary_keyword)

        non_primary_bk = BriefKeywordFactory.build(
            document=test_brief,
            keyword=secondary_keyword,
            is_primary=False,
        )
        db_session.add(non_primary_bk)

        # Create SERP query for this brief
        serp_query = SerpQueryFactory.build(document=test_brief, query="secondary test")
        db_session.add(serp_query)
        await db_session.commit()

        # Search by secondary keyword - should NOT return results
        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=secondary_keyword.id
        )

        assert len(results) == 0

    async def test_get_by_keyword_eager_loads_entries(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_keyword_and_serp: tuple[
            Brief, BriefKeyword, Keyword, SerpQuery
        ],
    ) -> None:
        """Test serp_entries are loaded."""
        _, _, keyword, serp_query = (
            test_brief_with_primary_keyword_and_serp
        )

        # Add entries to the serp query
        entry = SerpEntryFactory.build(
            serp_query=serp_query,
            rank=1,
            url="https://test.com",
            domain="test.com",
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=keyword.id
        )

        for query in results:
            # Should be accessible without lazy load error
            assert query.serp_entries is not None

    async def test_get_by_keyword_ordered_by_created_at_desc(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test results ordered by created_at descending."""
        # Create keyword
        keyword = KeywordFactory.build(keyword_text="order test kw")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create two briefs with the same primary keyword
        brief1 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(brief1)
        brief2 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(brief2)
        await db_session.commit()

        # Link keyword as primary to both briefs
        bk1 = BriefKeywordFactory.build(
            document=brief1, keyword=keyword, is_primary=True
        )
        db_session.add(bk1)
        bk2 = BriefKeywordFactory.build(
            document=brief2, keyword=keyword, is_primary=True
        )
        db_session.add(bk2)
        await db_session.commit()

        # Create SERP queries with different timestamps
        older_query = SerpQueryFactory.build(document=brief1, query="older")
        older_query.created_at = datetime.now(UTC) - timedelta(days=1)
        db_session.add(older_query)

        newer_query = SerpQueryFactory.build(document=brief2, query="newer")
        newer_query.created_at = datetime.now(UTC)
        db_session.add(newer_query)
        await db_session.commit()

        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=keyword.id
        )

        assert len(results) >= 2
        assert results[0].created_at >= results[1].created_at

    async def test_get_by_keyword_pagination(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test skip and limit work correctly."""
        keyword = KeywordFactory.build(keyword_text="pagination kw")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        for i in range(5):
            brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
            db_session.add(brief)
            await db_session.commit()

            bk = BriefKeywordFactory.build(
                document=brief, keyword=keyword, is_primary=True
            )
            db_session.add(bk)

            query = SerpQueryFactory.build(document=brief, query=f"paginated {i}")
            db_session.add(query)

        await db_session.commit()

        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=keyword.id, skip=1, limit=2
        )

        assert len(results) == 2

    async def test_get_by_keyword_no_match_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test non-matching keyword_id returns empty list."""
        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=99999
        )

        assert results == []

    async def test_get_by_keyword_multiple_briefs_same_keyword(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test multiple briefs with same primary keyword all matched."""
        keyword = KeywordFactory.build(keyword_text="shared primary kw")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        created_queries = []
        for i in range(3):
            brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
            db_session.add(brief)
            await db_session.commit()

            bk = BriefKeywordFactory.build(
                document=brief, keyword=keyword, is_primary=True
            )
            db_session.add(bk)

            query = SerpQueryFactory.build(document=brief, query=f"multi brief {i}")
            db_session.add(query)
            await db_session.commit()
            await db_session.refresh(query)
            created_queries.append(query)

        results = await crud_serp_queries.get_by_keyword(
            db_session, keyword_id=keyword.id
        )

        result_ids = [q.id for q in results]
        for created_query in created_queries:
            assert created_query.id in result_ids


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpQueryCRUDGetLatestByKeyword:
    """Tests for SerpQueryCRUD.get_latest_by_keyword() method."""

    async def test_get_latest_by_keyword_returns_single(
        self,
        db_session: AsyncSession,
        test_brief_with_primary_keyword_and_serp: tuple[
            Brief, BriefKeyword, Keyword, SerpQuery
        ],
    ) -> None:
        """Test returns single most recent query."""
        _, _, keyword, serp_query = (
            test_brief_with_primary_keyword_and_serp
        )

        result = await crud_serp_queries.get_latest_by_keyword(
            db_session, keyword_id=keyword.id
        )

        assert result is not None
        assert result.id == serp_query.id

    async def test_get_latest_by_keyword_only_primary(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test only matches is_primary=True."""
        keyword = KeywordFactory.build(keyword_text="non primary latest")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        bk = BriefKeywordFactory.build(
            document=test_brief, keyword=keyword, is_primary=False
        )
        db_session.add(bk)

        query = SerpQueryFactory.build(document=test_brief, query="non primary test")
        db_session.add(query)
        await db_session.commit()

        result = await crud_serp_queries.get_latest_by_keyword(
            db_session, keyword_id=keyword.id
        )

        assert result is None

    async def test_get_latest_by_keyword_no_match_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test no match returns None."""
        result = await crud_serp_queries.get_latest_by_keyword(
            db_session, keyword_id=99999
        )

        assert result is None

    async def test_get_latest_by_keyword_returns_newest(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test returns the most recent query when multiple exist."""
        keyword = KeywordFactory.build(keyword_text="latest test kw")
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(brief)
        await db_session.commit()

        bk = BriefKeywordFactory.build(document=brief, keyword=keyword, is_primary=True)
        db_session.add(bk)

        # Create older query
        older_query = SerpQueryFactory.build(document=brief, query="older latest test")
        older_query.created_at = datetime.now(UTC) - timedelta(days=1)
        db_session.add(older_query)

        # Create newer query
        newer_query = SerpQueryFactory.build(document=brief, query="newer latest test")
        newer_query.created_at = datetime.now(UTC)
        db_session.add(newer_query)
        await db_session.commit()
        await db_session.refresh(newer_query)

        result = await crud_serp_queries.get_latest_by_keyword(
            db_session, keyword_id=keyword.id
        )

        assert result is not None
        assert result.id == newer_query.id


# =============================================================================
# SerpEntryCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDBasicOperations:
    """Tests for SerpEntryCRUD basic CRUD operations."""

    async def test_get_serp_entry_by_id(
        self,
        db_session: AsyncSession,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test retrieving a SERP entry by ID."""
        entry = test_serp_entries[0]

        retrieved = await crud_serp_entries.get(db_session, id=entry.id)

        assert retrieved is not None
        assert retrieved.id == entry.id
        assert retrieved.rank == entry.rank

    async def test_get_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test getting non-existent entry returns None."""
        result = await crud_serp_entries.get(db_session, id=99999)

        assert result is None

    async def test_update_serp_entry(
        self,
        db_session: AsyncSession,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test updating a SERP entry."""
        entry = test_serp_entries[0]

        update_data = SerpEntryUpdate(rank=99, snippet="Updated snippet")

        updated = await crud_serp_entries.update(
            db_session, db_obj=entry, obj_in=update_data
        )

        assert updated.rank == 99
        assert updated.snippet == "Updated snippet"
        assert updated.id == entry.id

    async def test_delete_serp_entry(
        self,
        db_session: AsyncSession,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test deleting a SERP entry."""
        entry = test_serp_entries[0]

        await crud_serp_entries.delete(db_session, id=entry.id)
        await db_session.refresh(entry)

        assert entry.is_deleted is True


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDGetMultiByIds:
    """Tests for SerpEntryCRUD.get_multi_by_ids() method."""

    async def test_get_multi_by_ids_returns_matching(
        self,
        db_session: AsyncSession,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test returns entries matching ID list."""
        ids = [test_serp_entries[0].id, test_serp_entries[1].id]

        results = await crud_serp_entries.get_multi_by_ids(db_session, ids=ids)

        assert len(results) == 2
        result_ids = [r.id for r in results]
        assert set(ids) == set(result_ids)

    async def test_get_multi_by_ids_partial_match(
        self,
        db_session: AsyncSession,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test returns only matching IDs (partial list)."""
        ids = [test_serp_entries[0].id, 99999]

        results = await crud_serp_entries.get_multi_by_ids(db_session, ids=ids)

        assert len(results) == 1
        assert results[0].id == test_serp_entries[0].id

    async def test_get_multi_by_ids_empty_list_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test empty ID list returns empty list."""
        results = await crud_serp_entries.get_multi_by_ids(db_session, ids=[])

        assert results == []

    async def test_get_multi_by_ids_all_nonexistent(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test all non-existent returns empty list."""
        results = await crud_serp_entries.get_multi_by_ids(
            db_session, ids=[0, -1]
        )

        assert len(results) == 0


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDGetByQuery:
    """Tests for SerpEntryCRUD.get_by_query() method."""

    async def test_get_by_query_returns_entries(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test returns entries for query_id."""
        ids = {e.id for e in test_serp_entries}
        results = await crud_serp_entries.get_by_query(
            db_session, query_id=test_serp_query.id
        )
        expected_ids = {e.id for e in results}

        assert len(results) == len(test_serp_entries)
        assert ids == expected_ids

    async def test_get_by_query_pagination_skip(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test skip parameter works."""
        results = await crud_serp_entries.get_by_query(
            db_session, query_id=test_serp_query.id, skip=2
        )

        assert len(results) == len(test_serp_entries) - 2

    async def test_get_by_query_pagination_limit(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
        test_serp_entries: list[SerpEntry],
    ) -> None:
        """Test limit parameter works."""
        # Ensure entries exist
        results = await crud_serp_entries.get_by_query(
            db_session, query_id=test_serp_query.id, limit=2
        )

        assert len(results) == 2

    async def test_get_by_query_no_entries_returns_empty(
        self,
        db_session: AsyncSession,
        test_brief: Brief,
    ) -> None:
        """Test no entries returns empty list."""
        # Create a query without entries
        empty_query = SerpQueryFactory.build(document=test_brief, query="empty query")
        db_session.add(empty_query)
        await db_session.commit()

        results = await crud_serp_entries.get_by_query(
            db_session, query_id=empty_query.id
        )

        assert results == []

    async def test_get_by_query_nonexistent_query_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test invalid query_id returns empty list."""
        results = await crud_serp_entries.get_by_query(db_session, query_id=99999)

        assert results == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDGetByDomain:
    """Tests for SerpEntryCRUD.get_by_domain() method."""

    async def test_get_by_domain_returns_matching(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test returns entries matching domain."""
        # Create entries with specific domain
        target_domain = "specific-domain.com"
        for i in range(3):
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=i + 1,
                url=f"https://{target_domain}/page{i}",
                domain=target_domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        results = await crud_serp_entries.get_by_domain(
            db_session, domain=target_domain
        )

        assert len(results) == 3
        assert all(e.domain == target_domain for e in results)

    async def test_get_by_domain_ordered_by_rank(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test results ordered by rank ascending."""
        domain = "ordered-domain.com"
        for rank in [5, 1, 3]:
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=rank,
                url=f"https://{domain}/page{rank}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        results = await crud_serp_entries.get_by_domain(db_session, domain=domain)

        ranks = [e.rank for e in results]
        assert ranks == [1, 3, 5]

    async def test_get_by_domain_pagination(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test skip and limit work correctly."""
        domain = "paginated-domain.com"
        for i in range(5):
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=i + 1,
                url=f"https://{domain}/page{i}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        results = await crud_serp_entries.get_by_domain(
            db_session, domain=domain, skip=1, limit=2
        )

        assert len(results) == 2

    async def test_get_by_domain_no_match_returns_empty(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test non-matching domain returns empty list."""
        results = await crud_serp_entries.get_by_domain(
            db_session, domain="nonexistent-domain-xyz.com"
        )

        assert results == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDGetCompetitorAnalysis:
    """Tests for SerpEntryCRUD.get_competitor_analysis() method."""

    async def test_get_competitor_analysis_returns_dict(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test returns dict with expected structure."""
        domain = "analysis-domain.com"
        entry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            rank=1,
            url=f"https://{domain}/page",
            domain=domain,
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain=domain
        )

        assert isinstance(result, dict)
        assert result["domain"] == domain
        assert "total_rankings" in result
        assert "average_position" in result
        assert "visibility_score" in result
        assert "ranking_distribution" in result
        assert "trending_keywords" in result

    async def test_get_competitor_analysis_total_rankings(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test total_rankings is correct count."""
        domain = "count-domain.com"
        for i in range(5):
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=i + 1,
                url=f"https://{domain}/page{i}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain=domain
        )

        assert result["total_rankings"] == 5

    async def test_get_competitor_analysis_average_position(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test average_position calculated correctly."""
        domain = "average-domain.com"
        # Ranks: 2, 4, 6 -> average = 4
        for rank in [2, 4, 6]:
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=rank,
                url=f"https://{domain}/page{rank}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain=domain
        )

        assert result["average_position"] == 4.0

    async def test_get_competitor_analysis_ranking_distribution(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test distribution buckets are correct."""
        domain = "dist-domain.com"
        # Create entries in different buckets
        ranks = [1, 3, 5, 10, 15, 25]  # 2 in 1-3, 2 in 4-10, 1 in 11-20, 1 in 21+
        for rank in ranks:
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=rank,
                url=f"https://{domain}/page{rank}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain=domain
        )

        assert result["ranking_distribution"]["1-3"] == 2
        assert result["ranking_distribution"]["4-10"] == 2
        assert result["ranking_distribution"]["11-20"] == 1
        assert result["ranking_distribution"]["21+"] == 1

    async def test_get_competitor_analysis_visibility_score(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test visibility_score is calculated."""
        domain = "vis-domain.com"
        entry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            rank=1,  # Position 1 = weight 1.0
            url=f"https://{domain}/page",
            domain=domain,
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain=domain
        )

        assert result["visibility_score"] == 1.0

    async def test_get_competitor_analysis_no_entries_returns_zeros(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test no entries returns zero metrics."""
        result = await crud_serp_entries.get_competitor_analysis(
            db_session, domain="empty-domain-xyz.com"
        )

        assert result["total_rankings"] == 0
        assert result["average_position"] == 0
        assert result["visibility_score"] == 0.0


@pytest.mark.asyncio
@pytest.mark.crud
class TestSerpEntryCRUDCalculateVisibilityScore:
    """Tests for SerpEntryCRUD._calculate_visibility_score() method."""

    async def test_visibility_score_position_1(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test position 1 gets full weight (1.0)."""
        entry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            rank=1,
            url="https://pos1.com",
            domain="pos1.com",
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        entries = await crud_serp_entries.get_by_domain(db_session, domain="pos1.com")
        score = crud_serp_entries._calculate_visibility_score(entries)

        assert score == 1.0

    async def test_visibility_score_position_10(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test position 10 gets 0.1 weight."""
        entry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            rank=10,
            url="https://pos10.com",
            domain="pos10.com",
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        entries = await crud_serp_entries.get_by_domain(db_session, domain="pos10.com")
        score = crud_serp_entries._calculate_visibility_score(entries)

        assert score == 0.1

    async def test_visibility_score_position_11_plus(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test positions > 10 get 0 weight."""
        entry = SerpEntryFactory.build(
            serp_query=test_serp_query,
            rank=11,
            url="https://pos11.com",
            domain="pos11.com",
            competitor_page=None,
        )
        db_session.add(entry)
        await db_session.commit()

        entries = await crud_serp_entries.get_by_domain(db_session, domain="pos11.com")
        score = crud_serp_entries._calculate_visibility_score(entries)

        assert score == 0.0

    async def test_visibility_score_empty_list(
        self,
    ) -> None:
        """Test empty list returns 0.0."""
        score = crud_serp_entries._calculate_visibility_score([])

        assert score == 0.0

    async def test_visibility_score_multiple_entries(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test average calculation is correct."""
        domain = "multi-vis.com"
        # Position 1 = 1.0, Position 2 = 0.9 -> average = (1.0 + 0.9) / 2 = 0.95
        for rank in [1, 2]:
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=rank,
                url=f"https://{domain}/page{rank}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        entries = await crud_serp_entries.get_by_domain(db_session, domain=domain)
        score = crud_serp_entries._calculate_visibility_score(entries)

        assert score == 0.95

    async def test_visibility_score_mixed_positions(
        self,
        db_session: AsyncSession,
        test_serp_query: SerpQuery,
    ) -> None:
        """Test mixed positions calculated correctly."""
        domain = "mixed-vis.com"
        # Positions: 1 (1.0), 5 (0.6), 11 (0.0) -> average = 1.6 / 3 = 0.533...
        for rank in [1, 5, 11]:
            entry = SerpEntryFactory.build(
                serp_query=test_serp_query,
                rank=rank,
                url=f"https://{domain}/page{rank}",
                domain=domain,
                competitor_page=None,
            )
            db_session.add(entry)
        await db_session.commit()

        entries = await crud_serp_entries.get_by_domain(db_session, domain=domain)
        score = crud_serp_entries._calculate_visibility_score(entries)

        expected = (1.0 + 0.6 + 0.0) / 3
        assert abs(score - expected) < 0.001
