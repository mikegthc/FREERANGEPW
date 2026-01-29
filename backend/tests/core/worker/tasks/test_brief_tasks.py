"""Tests for brief_tasks module.

Tests the attach_missing_sections function which attaches missing sections to a brief based on templates.
"""

from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.worker.tasks.brief_tasks import attach_missing_sections
from src.app.models.enums import CountryEnum, LanguageEnum, PageType
from src.app.models.seo import Brief, BriefSection
from src.app.models.tenant import Tenant
from src.app.models.user import User
from tests.factories.seo import BriefFactory, BriefSectionFactory, SectionTemplateFactory
from tests.factories.tracked_page import TrackedPageFactory

# Required sections that attach_missing_sections creates
REQUIRED_SECTIONS = [
    "overview",
    "keyword_analysis",
    "competitor_analysis",
    "seo_structure",
    "performance",
    "content_analysis",
]


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsRedisValidation:
    """Tests for Redis connection validation."""

    async def test_attach_missing_sections_no_redis_returns_error(
        self, worker_ctx: dict[str, Any]
    ) -> None:
        """Returns error when Redis not in context."""
        # Arrange - worker_ctx without redis
        ctx_without_redis = {k: v for k, v in worker_ctx.items() if k != "redis"}

        # Act
        result = await attach_missing_sections(ctx_without_redis, brief_id=1)

        # Assert
        assert result == "Error: Redis connection not found"


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsBriefNotFound:
    """Tests for brief not found scenarios."""

    async def test_attach_missing_sections_brief_not_found_returns_error(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
    ) -> None:
        """Returns error for non-existent brief."""
        # Arrange - create context manager that returns our test session
        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act - use non-existent brief_id
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=99999)

            # Assert
            assert result == "Error: Brief not found [brief_id=99999]"

    async def test_attach_missing_sections_deleted_brief_returns_error(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Returns error for soft-deleted brief."""
        # Arrange - create a soft-deleted brief
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            is_deleted=True,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=brief.id)

            # Assert
            assert result == f"Error: Brief not found [brief_id={brief.id}]"


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsSectionCreation:
    """Tests for section creation scenarios."""

    async def test_attach_missing_sections_creates_all_sections_for_new_brief(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Creates all 6 required sections when none exist."""
        # Arrange
        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert - verify result message
            assert "Successfully created 6 missing sections" in result

            # Verify sections were created in database
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.is_deleted == False,
            )
            sections_result = await db_session.execute(stmt)
            sections = sections_result.scalars().all()
            section_names = {s.name for s in sections}

            assert section_names == set(REQUIRED_SECTIONS)

    async def test_attach_missing_sections_creates_only_missing_sections(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Skips existing sections, creates only missing ones."""
        # Arrange - create 2 existing sections
        existing_section_names = ["overview", "performance"]
        for name in existing_section_names:
            section = BriefSectionFactory.build(
                document=test_brief,
                name=name,
            )
            db_session.add(section)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert - should create 4 sections (6 - 2 existing)
            assert "Successfully created 4 missing sections" in result

            # Verify total sections
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.is_deleted == False,
            )
            sections_result = await db_session.execute(stmt)
            sections = sections_result.scalars().all()

            assert len(sections) == 6
            section_names = {s.name for s in sections}
            assert section_names == set(REQUIRED_SECTIONS)

    async def test_attach_missing_sections_no_missing_sections_returns_message(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Returns 'No missing sections' when all exist."""
        # Arrange - create all required sections
        for name in REQUIRED_SECTIONS:
            section = BriefSectionFactory.build(
                document=test_brief,
                name=name,
            )
            db_session.add(section)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            assert result == "No missing sections to create"


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsTemplateResolution:
    """Tests for template resolution scenarios."""

    async def test_attach_missing_sections_uses_brief_language_templates(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Uses templates matching brief's language."""
        # Arrange - create German template for overview section
        template = SectionTemplateFactory.build(
            section_type="overview",
            language=LanguageEnum.DE,
            default_text="Deutsche Übersicht für {{focus_keyword}}",
        )
        db_session.add(template)
        await db_session.commit()
        await db_session.refresh(template)

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            assert "Successfully created" in result

            # Verify overview section uses German template
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert section.template_id == template.id
            assert "Deutsche Übersicht" in section.content

    async def test_attach_missing_sections_falls_back_to_english_templates(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Falls back to EN templates when none for brief's language."""
        # Arrange - create brief with French language (no templates for FR)
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            language=LanguageEnum.FR,
            country=CountryEnum.FR,
            focus_keyword="test keyword",
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        # Create English template only
        en_template = SectionTemplateFactory.build(
            section_type="overview",
            language=LanguageEnum.EN,
            default_text="English overview for {{focus_keyword}}",
        )
        db_session.add(en_template)
        await db_session.commit()
        await db_session.refresh(en_template)

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=brief.id)

            # Assert
            assert "Successfully created" in result

            # Verify overview uses English fallback template
            stmt = select(BriefSection).where(
                BriefSection.document_id == brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert section.template_id == en_template.id
            assert section.content == "English overview for test keyword"

    async def test_attach_missing_sections_uses_fallback_content_without_templates(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Creates sections with fallback content when no templates exist."""
        # Arrange - no templates exist

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            assert "Successfully created 6 missing sections" in result

            # Verify sections have fallback content
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert section.template_id is None
            assert "# Overview" in section.content
            assert "Content will be available after processing" in section.content


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsPlaceholderReplacement:
    """Tests for template placeholder replacement."""

    async def test_attach_missing_sections_replaces_focus_keyword_placeholder(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """{{focus_keyword}} placeholder is replaced correctly."""
        # Arrange
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            focus_keyword="SEO optimization",
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        template = SectionTemplateFactory.build(
            section_type="overview",
            language=brief.language,
            default_text="This brief targets {{focus_keyword}} as the main keyword.",
        )
        db_session.add(template)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=brief.id)

            # Assert
            assert "Successfully created" in result

            stmt = select(BriefSection).where(
                BriefSection.document_id == brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert "SEO optimization" in section.content
            assert "{{focus_keyword}}" not in section.content

    async def test_attach_missing_sections_replaces_page_url_placeholder(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """{{page_url}} placeholder is replaced from tracked page."""
        # Arrange - create tracked page for the brief
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            main_url="https://example.com/seo-page",
        )
        db_session.add(tracked_page)
        await db_session.commit()

        template = SectionTemplateFactory.build(
            section_type="overview",
            language=test_brief.language,
            default_text="Analyzing page at {{page_url}}.",
        )
        db_session.add(template)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert "https://example.com/seo-page" in section.content
            assert "{{page_url}}" not in section.content

    async def test_attach_missing_sections_replaces_page_type_placeholder(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """{{page_type}} placeholder is replaced from tracked page."""
        # Arrange
        tracked_page = TrackedPageFactory.build(
            document=test_brief,
            tenant=test_brief.tenant,
            page_type=PageType.ARTICLE,
        )
        db_session.add(tracked_page)
        await db_session.commit()

        template = SectionTemplateFactory.build(
            section_type="overview",
            language=test_brief.language,
            default_text="Page type: {{page_type}}",
        )
        db_session.add(template)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert "article" in section.content.lower()
            assert "{{page_type}}" not in section.content

    async def test_attach_missing_sections_replaces_country_and_language_placeholders(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """{{country}} and {{language}} placeholders are replaced."""
        # Arrange
        brief = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )
        db_session.add(brief)
        await db_session.commit()
        await db_session.refresh(brief)

        template = SectionTemplateFactory.build(
            section_type="overview",
            language=brief.language,
            default_text="Target market: {{country}}, Language: {{language}}",
        )
        db_session.add(template)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=brief.id)

            # Assert
            stmt = select(BriefSection).where(
                BriefSection.document_id == brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            assert "DE" in section.content or "de" in section.content.lower()
            assert "{{country}}" not in section.content
            assert "{{language}}" not in section.content

    async def test_attach_missing_sections_handles_missing_tracked_page(
        self,
        db_session: AsyncSession,
        worker_ctx_with_redis: dict[str, Any],
        test_brief: Brief,
    ) -> None:
        """Empty strings for URL/page_type when no tracked page exists."""
        # Arrange - no tracked page for brief
        template = SectionTemplateFactory.build(
            section_type="overview",
            language=test_brief.language,
            default_text="URL: {{page_url}}, Type: {{page_type}}",
        )
        db_session.add(template)
        await db_session.commit()

        @asynccontextmanager
        async def mock_get_db_session():
            yield db_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=test_brief.id)

            # Assert
            stmt = select(BriefSection).where(
                BriefSection.document_id == test_brief.id,
                BriefSection.name == "overview",
            )
            section_result = await db_session.execute(stmt)
            section = section_result.scalar_one()

            # Placeholders should be replaced with empty strings
            assert "{{page_url}}" not in section.content
            assert "{{page_type}}" not in section.content
            assert "URL: , Type: " in section.content


@pytest.mark.integration
@pytest.mark.asyncio
class TestAttachMissingSectionsErrorHandling:
    """Tests for error handling scenarios."""

    async def test_attach_missing_sections_database_error_rollback(
        self,
        worker_ctx_with_redis: dict[str, Any],
    ) -> None:
        """Rolls back on database exception and returns error."""
        # Arrange - mock db_session that raises exception on commit
        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(side_effect=Exception("Database error"))
        mock_session.rollback = AsyncMock()

        @asynccontextmanager
        async def mock_get_db_session():
            yield mock_session

        with patch(
            "src.app.core.worker.tasks.brief_tasks.get_db_session",
            mock_get_db_session,
        ):
            # Act
            result = await attach_missing_sections(worker_ctx_with_redis, brief_id=1)

            # Assert
            assert "Error:" in result
            assert "Database error" in result
            mock_session.rollback.assert_called_once()
