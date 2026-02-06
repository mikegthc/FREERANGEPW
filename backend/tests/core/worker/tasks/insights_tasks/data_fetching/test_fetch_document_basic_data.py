"""Tests for fetch_document_basic_data function.

Tests the data fetching logic for document basic data from briefs.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.insights_tasks.data_fetching import fetch_document_basic_data
from src.app.models.enums import LanguageEnum
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories import (
    BriefKeywordFactory,
    KeywordFactory,
    TrackedPageFactory,
)
from tests.factories.seo import BriefFactory


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchDocumentBasicDataBriefNotFound:
    """Tests for brief not found scenarios."""

    async def test_returns_all_none_when_brief_not_found(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Returns tuple of None values when document_id doesn't exist."""
        # Act
        result = await fetch_document_basic_data(document_id=99999, db=db_session)

        # Assert
        assert result == (None, None, None, None)


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchDocumentBasicDataHappyPath:
    """Tests for successful data retrieval scenarios."""

    async def test_returns_all_data_when_brief_has_tracked_page_and_primary_keyword(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns complete data when brief has tracked page and matching primary keyword."""
        # Arrange - create brief with specific focus_keyword
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test focus keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create tracked page
        tracked_page = TrackedPageFactory.build(
            document=brief,
            tenant=test_tenant,
            main_url="https://example.com/test-page",
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        # Create keyword with matching text and specific intent
        keyword = KeywordFactory.build(
            keyword_text="test focus keyword",
            intent="informational",
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create primary brief keyword
        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert
        assert result == (
            "https://example.com/test-page",
            "en",
            "test focus keyword",
            "informational",
        )

    async def test_language_enum_converted_to_string_value(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Verifies language enum is properly converted to string value."""
        # Arrange - create brief with DE language
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="keyword",
            language=LanguageEnum.DE,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - language should be "de" string, not LanguageEnum.DE
        tracked_page_url, language, focus_keyword, focus_keyword_intent = result
        assert language == "de"


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchDocumentBasicDataPartialData:
    """Tests for scenarios with partially available data."""

    async def test_returns_none_url_when_no_tracked_page(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns None for tracked_page_url when no tracked page exists."""
        # Arrange - create brief without tracked page
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create keyword with matching text
        keyword = KeywordFactory.build(
            keyword_text="test keyword",
            intent="transactional",
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create primary brief keyword
        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert
        assert result == (None, "en", "test keyword", "transactional")

    async def test_returns_none_intent_when_no_primary_keyword(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns None for focus_keyword_intent when no primary keyword exists."""
        # Arrange - create brief with tracked page but no primary keyword
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        tracked_page = TrackedPageFactory.build(
            document=brief,
            tenant=test_tenant,
            main_url="https://example.com/page",
        )
        db_session.add(tracked_page)
        await db_session.commit()
        await db_session.refresh(tracked_page)

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - intent is None because no primary keyword matches focus_keyword
        assert result == ("https://example.com/page", "en", "test keyword", None)

    async def test_returns_none_intent_when_keyword_text_does_not_match_focus_keyword(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns None for intent when primary keyword text doesn't match focus_keyword."""
        # Arrange - create brief with non-matching primary keyword
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="focus keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create keyword with DIFFERENT text than focus_keyword
        keyword = KeywordFactory.build(
            keyword_text="different keyword",
            intent="informational",
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create primary brief keyword
        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - intent is None because keyword_text != focus_keyword
        assert result == (None, "en", "focus keyword", None)

    async def test_returns_none_intent_when_brief_keyword_is_not_primary(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns None for intent when matching keyword is not marked as primary."""
        # Arrange - create brief with non-primary keyword
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create keyword with matching text
        keyword = KeywordFactory.build(
            keyword_text="test keyword",
            intent="commercial",
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create brief keyword that is NOT primary
        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=False,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - intent is None because is_primary=False
        assert result == (None, "en", "test keyword", None)

    async def test_returns_none_intent_when_brief_keyword_is_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns None for intent when primary keyword is soft-deleted."""
        # Arrange - create brief with deleted primary keyword
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        keyword = KeywordFactory.build(
            keyword_text="test keyword",
            intent="navigational",
        )
        db_session.add(keyword)
        await db_session.commit()
        await db_session.refresh(keyword)

        # Create deleted primary brief keyword
        brief_keyword = BriefKeywordFactory.build(
            document=brief,
            keyword=keyword,
            is_primary=True,
            is_deleted=True,
        )
        db_session.add(brief_keyword)
        await db_session.commit()

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - intent is None because brief keyword is deleted
        assert result == (None, "en", "test keyword", None)


@pytest.mark.integration
@pytest.mark.asyncio
class TestFetchDocumentBasicDataMultipleTrackedPages:
    """Tests for scenarios with multiple tracked pages."""

    async def test_returns_first_tracked_page_by_id_when_multiple_exist(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns URL from tracked page with lowest ID when multiple exist."""
        # Arrange - create brief with multiple tracked pages
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="test keyword",
            language=LanguageEnum.EN,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create first tracked page (will have lower ID)
        tracked_page_1 = TrackedPageFactory.build(
            document=brief,
            tenant=test_tenant,
            main_url="https://example.com/first-page",
        )
        db_session.add(tracked_page_1)
        await db_session.commit()
        await db_session.refresh(tracked_page_1)

        # Create second tracked page (will have higher ID)
        tracked_page_2 = TrackedPageFactory.build(
            document=brief,
            tenant=test_tenant,
            main_url="https://example.com/second-page",
        )
        db_session.add(tracked_page_2)
        await db_session.commit()
        await db_session.refresh(tracked_page_2)

        # Act
        result = await fetch_document_basic_data(document_id=brief.id, db=db_session)

        # Assert - should return first tracked page's URL
        tracked_page_url, language, focus_keyword, focus_keyword_intent = result
        assert tracked_page_url == "https://example.com/first-page"
        assert language == "en"
        assert focus_keyword == "test keyword"
