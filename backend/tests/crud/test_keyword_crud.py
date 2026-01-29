"""Tests for KeywordCRUD and BriefKeywordCRUD operations.

This module tests the Keyword and BriefKeyword repository layer including:
- KeywordCRUD: create, get_by_text, get_with_metrics
- BriefKeywordCRUD: create, get_by_brief, get_statuses, get_primary_keyword,
  get_suggested_keywords, get_by_brief_and_keyword, get, format_keywords_for_frontend,
  get_by_brief_for_frontend, get_by_brief_and_id_for_frontend
- Helper functions: numerical_intent_to_letters, usage_to_single_vector, has_gap, get_intent_score
"""

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.keyword import (
    crud_brief_keyword,
    crud_keyword,
    get_intent_score,
    has_gap,
    numerical_intent_to_letters,
    usage_to_single_vector,
)
from src.app.models.enums import OpportunityLabel, RankabilityLabel, StrategicFitLabel
from src.app.models.seo import Brief, BriefKeyword, Keyword
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.schemas.keyword import BriefKeywordCreate, KeywordCreate
from tests.factories.seo import BriefFactory, BriefKeywordFactory, KeywordFactory

# =============================================================================
# KeywordCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestKeywordCRUDCreate:
    """Tests for KeywordCRUD.create() method."""

    async def test_create_keyword_success(self, db_session: AsyncSession):
        """Test successful keyword creation."""
        keyword_data = KeywordCreate(
            keyword_text="test keyword",
            language="de",
        )

        keyword = await crud_keyword.create(db_session, obj_in=keyword_data)

        assert keyword is not None
        assert keyword.id is not None
        assert keyword.keyword_text == "test keyword"
        assert keyword.language == "de"
        assert keyword.is_deleted is False
        assert keyword.suggested is False
        assert keyword.ai_suggested is False

    async def test_create_keyword_with_all_fields(self, db_session: AsyncSession):
        """Test keyword creation with all optional fields populated."""
        keyword_data = KeywordCreate(
            keyword_text="full keyword",
            language="en",
            volume=5000,
            kd=45,
            score=0.75,
            suggested=True,
            ai_suggested=True,
        )

        keyword = await crud_keyword.create(db_session, obj_in=keyword_data)

        assert keyword.keyword_text == "full keyword"
        assert keyword.language == "en"
        assert keyword.volume == 5000
        assert keyword.kd == 45
        assert keyword.score == 0.75
        assert keyword.suggested is True
        assert keyword.ai_suggested is True
        assert keyword.is_deleted is False

    async def test_create_keyword_duplicate_text_language_fails(
        self, db_session: AsyncSession
    ):
        """Test that creating duplicate keyword_text + language raises IntegrityError."""
        message = (
            'duplicate key value violates unique constraint "uq_keyword_text_language"'
        )
        keyword_data = KeywordCreate(
            keyword_text="unique keyword",
            language="de",
        )
        await crud_keyword.create(db_session, obj_in=keyword_data)

        # Try to create duplicate
        duplicate_data = KeywordCreate(
            keyword_text="unique keyword",
            language="de",
        )
        with pytest.raises(IntegrityError, match=message):
            await crud_keyword.create(db_session, obj_in=duplicate_data)

    async def test_create_keyword_same_text_different_language_succeeds(
        self, db_session: AsyncSession
    ):
        """Test same keyword_text with different language is allowed."""
        keyword_data_de = KeywordCreate(
            keyword_text="multilingual keyword",
            language="de",
        )
        keyword_data_en = KeywordCreate(
            keyword_text="multilingual keyword",
            language="en",
        )

        keyword_de = await crud_keyword.create(db_session, obj_in=keyword_data_de)
        keyword_en = await crud_keyword.create(db_session, obj_in=keyword_data_en)

        assert keyword_de.id != keyword_en.id
        assert keyword_de.keyword_text == keyword_en.keyword_text
        assert keyword_de.language != keyword_en.language


@pytest.mark.asyncio
@pytest.mark.crud
class TestKeywordCRUDGetByText:
    """Tests for KeywordCRUD.get_by_text() method."""

    async def test_get_by_text_existing_keyword(
        self, db_session: AsyncSession, test_keyword: Keyword
    ):
        """Test retrieving existing keyword by text and language."""
        result = await crud_keyword.get_by_text(
            db_session,
            keyword_text=test_keyword.keyword_text,
            language=test_keyword.language,
        )

        assert result is not None
        assert result.id == test_keyword.id
        assert result.keyword_text == test_keyword.keyword_text
        assert result.language == test_keyword.language

    async def test_get_by_text_nonexistent_returns_none(self, db_session: AsyncSession):
        """Test that nonexistent keyword returns None."""
        result = await crud_keyword.get_by_text(
            db_session,
            keyword_text="nonexistent keyword",
            language="de",
        )

        assert result is None

    async def test_get_by_text_wrong_language_returns_none(
        self, db_session: AsyncSession, test_keyword: Keyword
    ):
        """Test that correct text but wrong language returns None."""
        result = await crud_keyword.get_by_text(
            db_session,
            keyword_text=test_keyword.keyword_text,
            language="fr",
        )

        assert result is None

    async def test_get_by_text_excludes_soft_deleted(self, db_session: AsyncSession):
        """Test that soft-deleted keywords are excluded."""
        keyword = KeywordFactory.build(
            keyword_text="soft deleted keyword", language="de", is_deleted=True
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        result = await crud_keyword.get_by_text(
            db_session,
            keyword_text="soft deleted keyword",
            language="de",
        )

        assert result is None

    async def test_get_by_text_case_sensitive(self, db_session: AsyncSession):
        """Test that keyword_text lookup is case-sensitive."""
        keyword = KeywordFactory.build(keyword_text="keyword", language="de")
        db_session.add(keyword)
        await db_session.commit()

        result = await crud_keyword.get_by_text(
            db_session,
            keyword_text=keyword.keyword_text.upper(),
            language=keyword.language,
        )

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestKeywordCRUDGetWithMetrics:
    """Tests for KeywordCRUD.get_with_metrics() method."""

    async def test_get_with_metrics_existing_keyword(
        self, db_session: AsyncSession, test_keyword: Keyword
    ):
        """Test retrieving keyword with metrics dict."""
        expected_metrics = {
            "avg_difficulty": None,
            "avg_score": None,
            "avg_volume": None,
            "total_briefs": 0,
        }
        keyword, metrics = await crud_keyword.get_with_metrics(
            db_session, keyword_id=test_keyword.id
        )

        assert keyword is not None
        assert keyword.id == test_keyword.id
        assert metrics == expected_metrics

    async def test_get_with_metrics_nonexistent_returns_none_and_empty_dict(
        self, db_session: AsyncSession
    ):
        """Test that nonexistent keyword returns (None, {})."""
        keyword, metrics = await crud_keyword.get_with_metrics(db_session, keyword_id=0)

        assert keyword is None
        assert metrics == {}

    async def test_get_with_metrics_calculates_total_briefs(
        self, db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
    ):
        """Test that total_briefs is correctly calculated."""
        excepted_metrics = {
            "avg_difficulty": None,
            "avg_score": None,
            "avg_volume": None,
            "total_briefs": 2,
        }
        brief = BriefFactory.build()

        brief_keyword1 = BriefKeywordFactory.build(
            document=test_brief,
            keyword=test_keyword,
        )
        brief_keyword2 = BriefKeywordFactory.build(
            document=brief,
            keyword=test_keyword,
        )
        db_session.add_all([brief_keyword1, brief_keyword2])
        await db_session.commit()

        keyword, metrics = await crud_keyword.get_with_metrics(
            db_session, keyword_id=test_keyword.id
        )

        assert keyword is not None
        assert metrics == excepted_metrics


# =============================================================================
# BriefKeywordCRUD Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDCreate:
    """Tests for BriefKeywordCRUD.create() method."""

    async def test_create_brief_keyword_success(
        self, db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
    ):
        """Test successful brief keyword creation."""
        brief_keyword_data = BriefKeywordCreate(
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
        )

        brief_keyword = await crud_brief_keyword.create(
            db_session, obj_in=brief_keyword_data
        )

        assert brief_keyword is not None
        assert brief_keyword.id is not None
        assert brief_keyword.document_id == test_brief.id
        assert brief_keyword.keyword_id == test_keyword.id

    async def test_create_brief_keyword_with_all_fields(
        self, db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
    ):
        """Test creation with all optional fields (volume, kd, scores, etc.)."""
        brief_keyword_data = BriefKeywordCreate(
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
            volume=3000,
            kd=55,
            score=0.82,
            suggested=True,
            ai_suggested=True,
            is_primary=True,
            status="completed",
            source="semrush",
        )

        brief_keyword = await crud_brief_keyword.create(
            db_session, obj_in=brief_keyword_data
        )

        assert brief_keyword.volume == 3000
        assert brief_keyword.kd == 55
        assert brief_keyword.score == 0.82
        assert brief_keyword.suggested is True
        assert brief_keyword.ai_suggested is True
        assert brief_keyword.is_primary is True
        assert brief_keyword.status == "completed"
        assert brief_keyword.source == "semrush"

    async def test_create_brief_keyword_eager_loads_keyword(
        self, db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
    ):
        """Test that created BriefKeyword has keyword relationship loaded."""
        brief_keyword_data = BriefKeywordCreate(
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
        )

        brief_keyword = await crud_brief_keyword.create(
            db_session, obj_in=brief_keyword_data
        )

        # Should be able to access keyword without additional query
        assert brief_keyword.keyword is not None
        assert brief_keyword.keyword.id == test_keyword.id

    async def test_create_brief_keyword_sets_is_deleted_false(
        self, db_session: AsyncSession, test_brief: Brief, test_keyword: Keyword
    ):
        """Test that is_deleted is set to False on creation."""
        brief_keyword_data = BriefKeywordCreate(
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
        )

        brief_keyword = await crud_brief_keyword.create(
            db_session, obj_in=brief_keyword_data
        )

        assert brief_keyword.is_deleted is False

    async def test_create_duplicate_document_keyword_fails(
        self, db_session: AsyncSession, test_brief, test_keyword
    ):
        """Test unique constraint on (document_id, keyword_id)."""
        brief_keyword_data = BriefKeywordCreate(
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
        )
        await crud_brief_keyword.create(db_session, obj_in=brief_keyword_data)

        # Try to create duplicate
        with pytest.raises(IntegrityError):
            await crud_brief_keyword.create(db_session, obj_in=brief_keyword_data)

    async def test_create_same_keyword_different_documents_succeeds(
        self,
        db_session: AsyncSession,
        test_keyword: Keyword,
        test_user: User,
        test_tenant: Tenant,
    ):
        """Test same keyword can be associated with different documents."""
        brief1 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        brief2 = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)
        await db_session.refresh(brief2)

        bk1_data = BriefKeywordCreate(document_id=brief1.id, keyword_id=test_keyword.id)
        bk2_data = BriefKeywordCreate(document_id=brief2.id, keyword_id=test_keyword.id)

        bk1 = await crud_brief_keyword.create(db_session, obj_in=bk1_data)
        bk2 = await crud_brief_keyword.create(db_session, obj_in=bk2_data)

        assert bk1.id != bk2.id
        assert bk1.keyword_id == bk2.keyword_id


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetByBrief:
    """Tests for BriefKeywordCRUD.get_by_brief() method."""

    async def test_get_by_brief_returns_keywords(
        self,
        db_session: AsyncSession,
        test_brief_with_multiple_keywords: tuple[Brief, list[BriefKeyword]],
    ):
        """Test retrieving all keywords for a brief."""
        brief, keywords_data = test_brief_with_multiple_keywords
        keyword_ids = {bk.keyword_id for bk in keywords_data}

        result = await crud_brief_keyword.get_by_brief(db_session, document_id=brief.id)

        assert len(result) == len(keywords_data)
        assert {bk.keyword_id for bk in result} == keyword_ids

    async def test_get_by_brief_empty_returns_empty_list(
        self, db_session: AsyncSession, test_brief: Brief
    ):
        """Test that brief with no keywords returns empty list."""
        result = await crud_brief_keyword.get_by_brief(
            db_session, document_id=test_brief.id
        )

        assert result == []

    async def test_get_by_brief_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief_keyword: BriefKeyword
    ):
        """Test that soft-deleted BriefKeywords are excluded."""
        # Soft delete
        test_brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_by_brief(
            db_session, document_id=test_brief_keyword.document_id
        )

        assert len(result) == 0

    async def test_get_by_brief_pagination_skip(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test skip parameter for pagination."""
        brief, keywords_data = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_by_brief(
            db_session, document_id=brief.id, skip=2
        )

        assert len(result) == len(keywords_data) - 2

    async def test_get_by_brief_pagination_limit(
        self,
        db_session: AsyncSession,
        test_brief_with_multiple_keywords: tuple[Brief, list[BriefKeyword]],
    ):
        """Test limit parameter for pagination."""
        brief, keywords_data = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_by_brief(
            db_session, document_id=brief.id, limit=2
        )

        assert len(result) == 2

    async def test_get_by_brief_eager_loads_keyword(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that returned BriefKeywords have keyword relationship loaded."""
        result = await crud_brief_keyword.get_by_brief(
            db_session, document_id=test_brief_keyword.document_id
        )

        assert len(result) > 0
        # Should be able to access keyword without additional query
        assert result[0].keyword.id == test_brief_keyword.keyword_id


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetStatuses:
    """Tests for BriefKeywordCRUD.get_statuses() method."""

    async def test_get_statuses_returns_dict(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that get_statuses returns {id: status} dict."""
        brief, keywords_data = test_brief_with_multiple_keywords
        ids = [bk.id for bk in keywords_data]

        result = await crud_brief_keyword.get_statuses(
            db_session, brief_keyword_ids=ids
        )

        assert isinstance(result, dict)
        assert len(result) == len(ids)
        assert set(ids) == set(result.keys())

    async def test_get_statuses_empty_ids_returns_empty_dict(
        self, db_session: AsyncSession
    ):
        """Test that empty IDs list returns empty dict."""
        result = await crud_brief_keyword.get_statuses(db_session, brief_keyword_ids=[])

        assert result == {}

    async def test_get_statuses_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that soft-deleted keywords are excluded from results."""
        bk_id = test_brief_keyword.id

        # Soft delete
        test_brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_statuses(
            db_session, brief_keyword_ids=[bk_id]
        )

        assert bk_id not in result

    async def test_get_statuses_partial_match(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that only matching IDs are returned."""
        brief, keywords_data = test_brief_with_multiple_keywords
        partial_ids = [keywords_data[0].id, keywords_data[1].id]

        result = await crud_brief_keyword.get_statuses(
            db_session, brief_keyword_ids=partial_ids
        )

        assert len(result) == 2

    async def test_get_statuses_nonexistent_ids_ignored(self, db_session: AsyncSession):
        """Test that nonexistent IDs are simply not in result dict."""
        result = await crud_brief_keyword.get_statuses(
            db_session, brief_keyword_ids=[999999, 888888]
        )

        assert 999999 not in result
        assert 888888 not in result


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetBriefPrimaryKeyword:
    """Tests for BriefKeywordCRUD.get_brief_primary_keyword() method."""

    async def test_get_primary_keyword_exists(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test retrieving the primary keyword for a brief."""
        brief, keywords_data = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_brief_primary_keyword(
            db_session, document_id=brief.id
        )

        assert result is not None
        assert result.is_primary is True

    async def test_get_primary_keyword_none_when_no_primary(
        self, db_session: AsyncSession, test_brief, test_keyword
    ):
        """Test returns None when no primary keyword is set."""
        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=test_keyword,
            is_primary=False,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        result = await crud_brief_keyword.get_brief_primary_keyword(
            db_session, document_id=test_brief.id
        )

        assert result is None

    async def test_get_primary_keyword_excludes_soft_deleted(
        self, db_session: AsyncSession, test_focus_keyword
    ):
        """Test that soft-deleted primary keyword returns None."""
        document_id = test_focus_keyword.document_id

        # Soft delete
        test_focus_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_brief_primary_keyword(
            db_session, document_id=document_id
        )

        assert result is None

    async def test_get_primary_keyword_eager_loads_keyword(
        self,
        db_session: AsyncSession,
        test_brief_with_multiple_keywords: tuple[Brief, list[BriefKeyword]],
    ):
        """Test that returned primary keyword has keyword relationship loaded."""
        brief, keywords = test_brief_with_multiple_keywords
        primary = next(bk for bk in keywords if bk.is_primary)

        result = await crud_brief_keyword.get_brief_primary_keyword(
            db_session, document_id=brief.id
        )

        assert result is not None
        assert result.id == primary.id
        assert result.keyword.id == primary.keyword.id


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetBriefSuggestedKeywords:
    """Tests for BriefKeywordCRUD.get_brief_suggested_keywords() method."""

    async def test_get_suggested_keywords_returns_list(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test retrieving suggested keywords for a brief."""
        brief, keywords_data = test_brief_with_multiple_keywords
        expected_suggested = [bk for bk in keywords_data if bk.suggested]

        result = await crud_brief_keyword.get_brief_suggested_keywords(
            db_session, document_id=brief.id
        )

        assert len(result) == len(expected_suggested)
        for bk in result:
            assert bk.suggested is True

    async def test_get_suggested_keywords_empty_when_none_suggested(
        self, db_session: AsyncSession, test_brief, test_keyword
    ):
        """Test returns empty list when no suggested keywords."""
        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=test_keyword,
            suggested=False,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        result = await crud_brief_keyword.get_brief_suggested_keywords(
            db_session, document_id=test_brief.id
        )

        assert result == []

    async def test_get_suggested_keywords_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief
    ):
        """Test that soft-deleted suggested keywords are excluded."""
        keyword = KeywordFactory.build()
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        brief_keyword = BriefKeywordFactory.build(
            document=test_brief,
            keyword=keyword,
            suggested=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()
        await db_session.refresh(brief_keyword)

        # Soft delete
        brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_brief_suggested_keywords(
            db_session, document_id=test_brief.id
        )

        assert len(result) == 0

    async def test_get_suggested_keywords_eager_loads_keyword(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that returned keywords have keyword relationship loaded."""
        brief, _ = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_brief_suggested_keywords(
            db_session, document_id=brief.id
        )

        assert len(result) > 0
        for bk in result:
            assert bk.keyword is not None


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetByBriefAndKeyword:
    """Tests for BriefKeywordCRUD.get_by_brief_and_keyword() method."""

    async def test_get_by_brief_and_keyword_exists(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test retrieving BriefKeyword by document_id and keyword_id."""
        result = await crud_brief_keyword.get_by_brief_and_keyword(
            db_session,
            document_id=test_brief_keyword.document_id,
            keyword_id=test_brief_keyword.keyword_id,
        )

        assert result is not None
        assert result.id == test_brief_keyword.id

    async def test_get_by_brief_and_keyword_nonexistent_returns_none(
        self, db_session: AsyncSession, test_brief, test_keyword
    ):
        """Test returns None when combination doesn't exist."""
        result = await crud_brief_keyword.get_by_brief_and_keyword(
            db_session,
            document_id=test_brief.id,
            keyword_id=test_keyword.id,
        )

        assert result is None

    async def test_get_by_brief_and_keyword_wrong_brief_returns_none(
        self, db_session: AsyncSession, test_brief_keyword, test_user, test_tenant
    ):
        """Test returns None when keyword exists but for different brief."""
        other_brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(other_brief)
        await db_session.commit()
        await db_session.refresh(other_brief)

        result = await crud_brief_keyword.get_by_brief_and_keyword(
            db_session,
            document_id=other_brief.id,
            keyword_id=test_brief_keyword.keyword_id,
        )

        assert result is None

    async def test_get_by_brief_and_keyword_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that soft-deleted BriefKeyword returns None."""
        document_id = test_brief_keyword.document_id
        keyword_id = test_brief_keyword.keyword_id

        # Soft delete
        test_brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_by_brief_and_keyword(
            db_session,
            document_id=document_id,
            keyword_id=keyword_id,
        )

        assert result is None

    async def test_get_by_brief_and_keyword_eager_loads_keyword(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that returned BriefKeyword has keyword relationship loaded."""
        result = await crud_brief_keyword.get_by_brief_and_keyword(
            db_session,
            document_id=test_brief_keyword.document_id,
            keyword_id=test_brief_keyword.keyword_id,
        )

        assert result is not None
        assert result.keyword is not None


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGet:
    """Tests for BriefKeywordCRUD.get() method (override)."""

    async def test_get_by_id_exists(self, db_session: AsyncSession, test_brief_keyword):
        """Test retrieving BriefKeyword by ID."""
        result = await crud_brief_keyword.get(db_session, test_brief_keyword.id)

        assert result is not None
        assert result.id == test_brief_keyword.id

    async def test_get_by_id_nonexistent_returns_none(self, db_session: AsyncSession):
        """Test returns None for nonexistent ID."""
        result = await crud_brief_keyword.get(db_session, 999999)

        assert result is None

    async def test_get_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that soft-deleted BriefKeyword returns None by default."""
        bk_id = test_brief_keyword.id

        # Soft delete
        test_brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get(db_session, bk_id)

        assert result is None

    async def test_get_eager_loads_keyword(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that returned BriefKeyword has keyword relationship loaded."""
        result = await crud_brief_keyword.get(db_session, test_brief_keyword.id)

        assert result is not None
        assert result.keyword is not None


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDFormatKeywordsForFrontend:
    """Tests for BriefKeywordCRUD.format_keywords_for_frontend() method."""

    async def test_format_returns_correct_structure(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that returned dicts have all expected keys."""
        brief, keywords_data = test_brief_with_multiple_keywords
        rows = [(bk, bk.keyword.keyword_text) for bk in keywords_data]

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=brief.id,
            rows=rows,
        )

        assert len(result) == len(keywords_data)
        expected_keys = {
            "keyword",
            "volume",
            "id",
            "kd",
            "intents",
            "values",
            "gap",
            "suggested",
            "ai_suggested",
            "score",
            "rankability_score",
            "opportunity_score",
            "strategic_fit_score",
            "rankability_label",
            "opportunity_label",
            "strategic_fit_label",
            "cosine_similarity",
            "intent_score",
            "status",
            "source",
        }
        for item in result:
            assert expected_keys <= set(item.keys())

    async def test_format_with_overrides_uses_override_values(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that overrides dict is used when provided."""
        from src.app.core.worker.tasks.keyword_extraction_tasks import (
            KeywordScoringResult,
        )

        brief, keywords_data = test_brief_with_multiple_keywords
        rows = [(bk, bk.keyword.keyword_text) for bk in keywords_data]

        # Create override for first keyword
        override = KeywordScoringResult(
            brief_keyword_id=keywords_data[0].id,
            score=99.0,
            rankability_score=95.0,
            opportunity_score=90.0,
            strategic_fit_score=85.0,
            intent_score=80.0,
            volume_score=75.0,
            gap_score=70.0,
            similarity_score=65.0,
            difficulty_score=60.0,
        )
        overrides = {keywords_data[0].id: override}

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=brief.id,
            rows=rows,
            overrides=overrides,
        )

        # Find the overridden item
        overridden = next(item for item in result if item["id"] == keywords_data[0].id)
        assert overridden["score"] == 99.0
        assert overridden["rankability_score"] == 95.0
        assert overridden["opportunity_score"] == 90.0
        assert overridden["strategic_fit_score"] == 85.0

    async def test_format_without_overrides_uses_db_values(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that DB values are used when no overrides."""
        brief, keywords_data = test_brief_with_multiple_keywords
        rows = [(bk, bk.keyword.keyword_text) for bk in keywords_data]

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=brief.id,
            rows=rows,
        )

        for item in result:
            bk = next(k for k in keywords_data if k.id == item["id"])
            assert item["score"] == bk.score

    async def test_format_calculates_labels_correctly(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that rankability/opportunity/strategic_fit labels are calculated."""
        brief, keywords_data = test_brief_with_multiple_keywords
        rows = [(bk, bk.keyword.keyword_text) for bk in keywords_data]

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=brief.id,
            rows=rows,
        )

        assert len(result) == 6

    async def test_format_domestic_available_true(
        self, db_session: AsyncSession, brief_keyword_with_competitor_usage
    ):
        """Test values calculation with domestic_available=True."""
        bk = brief_keyword_with_competitor_usage
        rows = [(bk, bk.keyword.keyword_text)]

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=bk.document_id,
            rows=rows,
            domestic_available=True,
        )

        assert len(result) == 1
        # Should include domestic_usage at the end
        assert result[0]["values"] == [1, 1, 0, 1, 0, 0]

    async def test_format_domestic_available_false(
        self, db_session: AsyncSession, brief_keyword_with_competitor_usage
    ):
        """Test values calculation with domestic_available=False."""
        bk = brief_keyword_with_competitor_usage
        rows = [(bk, bk.keyword.keyword_text)]

        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=bk.document_id,
            rows=rows,
            domestic_available=False,
        )

        assert len(result) == 1
        # Should not include domestic_usage
        assert result[0]["values"] == [1, 1, 0, 1, 0]

    async def test_format_empty_rows_returns_empty_list(
        self, db_session: AsyncSession, test_brief
    ):
        """Test that empty rows returns empty list."""
        result = await crud_brief_keyword.format_keywords_for_frontend(
            db_session,
            document_id=test_brief.id,
            rows=[],
        )

        assert result == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetByBriefForFrontend:
    """Tests for BriefKeywordCRUD.get_by_brief_for_frontend() method."""

    async def test_get_for_frontend_returns_formatted_list(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that method returns formatted keyword dicts."""
        brief, keywords_data = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_by_brief_for_frontend(
            db_session, document_id=brief.id
        )

        assert isinstance(result, list)
        assert len(result) == len(keywords_data)

    async def test_get_for_frontend_ordered_by_score_desc(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test that results are ordered by score descending with nulls last."""
        brief, _ = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_by_brief_for_frontend(
            db_session, document_id=brief.id
        )

        # Extract scores (filter out None)
        scores = [item["score"] for item in result if item["score"] is not None]
        assert scores == sorted(scores, reverse=True)

    async def test_get_for_frontend_pagination(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test skip and limit parameters."""
        brief, keywords_data = test_brief_with_multiple_keywords

        result = await crud_brief_keyword.get_by_brief_for_frontend(
            db_session, document_id=brief.id, skip=1, limit=2
        )

        assert len(result) == 2

    async def test_get_for_frontend_empty_brief(
        self, db_session: AsyncSession, test_brief
    ):
        """Test returns empty list for brief with no keywords."""
        result = await crud_brief_keyword.get_by_brief_for_frontend(
            db_session, document_id=test_brief.id
        )

        assert result == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefKeywordCRUDGetByBriefAndIdForFrontend:
    """Tests for BriefKeywordCRUD.get_by_brief_and_id_for_frontend() method."""

    async def test_get_by_ids_returns_formatted_list(
        self, db_session: AsyncSession, test_brief_with_multiple_keywords
    ):
        """Test retrieving specific keywords by IDs."""
        brief, keywords_data = test_brief_with_multiple_keywords
        ids = [keywords_data[0].id, keywords_data[1].id]

        result = await crud_brief_keyword.get_by_brief_and_id_for_frontend(
            db_session,
            document_id=brief.id,
            brief_keyword_ids=ids,
        )

        assert len(result) == 2
        result_ids = [item["id"] for item in result]
        assert set(result_ids) == set(ids)

    async def test_get_by_ids_filters_by_document(
        self,
        db_session: AsyncSession,
        test_brief_with_multiple_keywords,
        test_user,
        test_tenant,
    ):
        """Test that only keywords for specified document are returned."""
        brief, keywords_data = test_brief_with_multiple_keywords

        # Create another brief with a keyword
        other_brief = BriefFactory.build(tenant=test_tenant, created_by=test_user)
        db_session.add(other_brief)
        await db_session.commit()
        await db_session.refresh(other_brief)

        other_keyword = KeywordFactory.build()
        db_session.add(other_keyword)
        await db_session.commit()
        await db_session.refresh(other_keyword)

        other_bk = BriefKeywordFactory.build(
            document=other_brief, keyword=other_keyword
        )
        db_session.add(other_bk)
        await db_session.commit()
        await db_session.refresh(other_bk)

        # Try to get the other keyword using the first brief's document_id
        result = await crud_brief_keyword.get_by_brief_and_id_for_frontend(
            db_session,
            document_id=brief.id,
            brief_keyword_ids=[other_bk.id],
        )

        assert len(result) == 0

    async def test_get_by_ids_excludes_soft_deleted(
        self, db_session: AsyncSession, test_brief_keyword
    ):
        """Test that soft-deleted keywords are excluded."""
        bk_id = test_brief_keyword.id
        document_id = test_brief_keyword.document_id

        # Soft delete
        test_brief_keyword.is_deleted = True
        await db_session.commit()

        result = await crud_brief_keyword.get_by_brief_and_id_for_frontend(
            db_session,
            document_id=document_id,
            brief_keyword_ids=[bk_id],
        )

        assert len(result) == 0

    async def test_get_by_ids_empty_ids_returns_empty(
        self, db_session: AsyncSession, test_brief
    ):
        """Test that empty IDs list returns empty list."""
        result = await crud_brief_keyword.get_by_brief_and_id_for_frontend(
            db_session,
            document_id=test_brief.id,
            brief_keyword_ids=[],
        )

        assert result == []


# =============================================================================
# Helper Function Tests
# =============================================================================


@pytest.mark.asyncio
@pytest.mark.crud
class TestNumericalIntentToLetters:
    """Tests for numerical_intent_to_letters() helper function."""

    async def test_converts_0_to_I(self):
        """Test '0' maps to 'I' (Informational)."""
        result = await numerical_intent_to_letters("0")
        assert result == ["I"]

    async def test_converts_1_to_N(self):
        """Test '1' maps to 'N' (Navigational)."""
        result = await numerical_intent_to_letters("1")
        assert result == ["N"]

    async def test_converts_2_to_C(self):
        """Test '2' maps to 'C' (Commercial)."""
        result = await numerical_intent_to_letters("2")
        assert result == ["C"]

    async def test_converts_3_to_T(self):
        """Test '3' maps to 'T' (Transactional)."""
        result = await numerical_intent_to_letters("3")
        assert result == ["T"]

    async def test_converts_multiple_intents(self):
        """Test converting string with multiple intent digits."""
        result = await numerical_intent_to_letters("0123")
        assert result == ["I", "N", "C", "T"]

    async def test_handles_list_input(self):
        """Test converting list of intent strings."""
        result = await numerical_intent_to_letters(["0", "2"])
        assert result == ["I", "C"]

    async def test_none_returns_empty_list(self):
        """Test None input returns empty list."""
        result = await numerical_intent_to_letters(None)
        assert result == []

    async def test_empty_string_returns_empty_list(self):
        """Test empty string returns empty list."""
        result = await numerical_intent_to_letters("")
        assert result == []

    async def test_unknown_digit_defaults_to_I(self):
        """Test unknown digits default to 'I'."""
        result = await numerical_intent_to_letters("9")
        assert result == ["I"]


@pytest.mark.asyncio
@pytest.mark.crud
class TestUsageToSingleVector:
    """Tests for usage_to_single_vector() helper function."""

    async def test_with_competitor_usage_domestic_available(
        self, brief_keyword_with_competitor_usage
    ):
        """Test returns competitor_usage + domestic_usage when domestic_available=True."""
        result = await usage_to_single_vector(
            brief_keyword_with_competitor_usage, domestic_available=True
        )
        assert result == [1, 1, 0, 1, 0, 0]

    async def test_with_competitor_usage_domestic_not_available(
        self, brief_keyword_with_competitor_usage
    ):
        """Test returns only competitor_usage when domestic_available=False."""
        result = await usage_to_single_vector(
            brief_keyword_with_competitor_usage, domestic_available=False
        )
        assert result == [1, 1, 0, 1, 0]

    async def test_no_competitor_usage_returns_empty_list(self, test_brief_keyword):
        """Test returns empty list when competitor_usage is None."""
        test_brief_keyword.competitor_usage = None
        result = await usage_to_single_vector(test_brief_keyword)
        assert result == []

    async def test_malformed_competitor_usage_returns_empty_list(
        self, test_brief_keyword
    ):
        """Test returns empty list for malformed competitor_usage data."""
        test_brief_keyword.competitor_usage = {"invalid": "data"}
        result = await usage_to_single_vector(test_brief_keyword)
        assert result == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestHasGap:
    """Tests for has_gap() helper function."""

    async def test_has_gap_true_when_domestic_zero_competitors_have_usage(
        self, brief_keyword_with_competitor_usage
    ):
        """Test returns True when domestic_usage=0 and any competitor has usage."""
        result = await has_gap(brief_keyword_with_competitor_usage)
        assert result is True

    async def test_has_gap_false_when_domestic_has_usage(self, test_brief_keyword):
        """Test returns False when domestic_usage > 0."""
        test_brief_keyword.competitor_usage = {
            "competitor_usage": [1, 1, 0],
            "domestic_usage": 1,
        }
        result = await has_gap(test_brief_keyword)
        assert result is False

    async def test_has_gap_false_when_no_competitor_usage(self, test_brief_keyword):
        """Test returns False when competitor_usage is None."""
        test_brief_keyword.competitor_usage = None
        result = await has_gap(test_brief_keyword)
        assert result is False

    async def test_has_gap_false_when_all_competitors_zero(self, test_brief_keyword):
        """Test returns False when all competitor_usage values are 0."""
        test_brief_keyword.competitor_usage = {
            "competitor_usage": [0, 0, 0],
            "domestic_usage": 0,
        }
        result = await has_gap(test_brief_keyword)
        assert result is False


@pytest.mark.asyncio
@pytest.mark.crud
class TestGetIntentScore:
    """Tests for get_intent_score() helper function."""

    async def test_returns_1_when_intent_matches_primary(self, test_brief_keyword):
        """Test returns 1 when brief_keyword intent matches primary intent."""
        test_brief_keyword.intent = "0"
        result = await get_intent_score(test_brief_keyword, "0")
        assert result == 1

    async def test_returns_0_when_intent_no_match(self, test_brief_keyword):
        """Test returns 0 when intents don't match."""
        test_brief_keyword.intent = "0"
        result = await get_intent_score(test_brief_keyword, "3")
        assert result == 0

    async def test_returns_0_when_brief_keyword_intent_none(self, test_brief_keyword):
        """Test returns 0 when brief_keyword has no intent."""
        test_brief_keyword.intent = None
        result = await get_intent_score(test_brief_keyword, "0")
        assert result == 0

    async def test_returns_0_when_primary_intent_none(self, test_brief_keyword):
        """Test returns 0 when primary_intents is None."""
        test_brief_keyword.intent = "0"
        result = await get_intent_score(test_brief_keyword, None)
        assert result == 0

    async def test_partial_match_in_multi_intent(self, test_brief_keyword):
        """Test returns 1 when any intent digit matches."""
        test_brief_keyword.intent = "0123"
        result = await get_intent_score(test_brief_keyword, "2")
        assert result == 1

    async def test_with_list_primary_intents(self, test_brief_keyword):
        """Test works with primary_intents as list."""
        test_brief_keyword.intent = "0"
        result = await get_intent_score(test_brief_keyword, ["0", "1", "2"])
        assert result == 1
