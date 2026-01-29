"""Tests for BriefCRUD operations.

This module tests the Brief repository layer including create, read, update, delete, and list operations with filtering.
"""

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.crud.brief import crud_briefs
from src.app.models.enums import CountryEnum, LanguageEnum
from src.app.schemas.brief import BriefCreate, BriefUpdate
from tests.factories.seo import BriefFactory
from tests.factories.user import TenantFactory, UserFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestBriefCRUD:
    """Test BriefCRUD operations."""

    async def test_create_brief_success(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test successful brief creation via CRUD."""

        brief_data = BriefCreate(
            title="Test SEO Brief",
            description="A test brief for SEO analysis",
            focus_keyword="test keyword",
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert brief.id is not None
        assert brief.title == "Test SEO Brief"
        assert brief.focus_keyword == "test keyword"
        assert brief.tenant_id == test_tenant.id
        assert brief.created_by_id == test_user.id

    async def test_create_brief_without_tenant_fails(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that brief creation without tenant_id fails."""

        brief_data = BriefCreate(
            title="Test Brief",
            focus_keyword="test",
            created_by_id=test_user.id,
            tenant_id=None,
        )

        with pytest.raises(HTTPException):  # HTTPException in actual code
            await crud_briefs.create(db_session, obj_in=brief_data)

    async def test_create_brief_tenant_not_exists_fails(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test that brief creation without tenant_id fails."""

        brief_data = BriefCreate(
            title="Test Brief",
            focus_keyword="test",
            created_by_id=test_user.id,
            tenant_id=0,
        )

        with pytest.raises(HTTPException):  # HTTPException in actual code
            await crud_briefs.create(db_session, obj_in=brief_data)

    async def test_get_brief_by_id(self, db_session: AsyncSession, test_brief):
        """Test retrieving a brief by ID."""

        retrieved = await crud_briefs.get(db_session, id=test_brief.id)

        assert retrieved is not None
        assert retrieved.id == test_brief.id

    async def test_get_nonexistent_brief_returns_none(
        self,
        db_session: AsyncSession,
    ):
        """Test that getting a non-existent brief returns None."""
        result = await crud_briefs.get(db_session, id=99999)

        assert result is None

    async def test_update_brief(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test updating a brief."""

        update_data = BriefUpdate(title="Updated Title")

        updated = await crud_briefs.update(
            db_session, db_obj=test_brief, obj_in=update_data
        )

        assert updated.title == "Updated Title"
        assert updated.id == test_brief.id

    async def test_soft_delete_brief(
        self,
        db_session: AsyncSession,
        test_brief,
    ):
        """Test soft deleting a brief."""

        await crud_briefs.delete(db_session, id=test_brief.id)

        # Refresh to get updated state
        await db_session.refresh(test_brief)

        # Brief should be soft deleted (is_deleted = True)
        assert test_brief.is_deleted is True

    async def test_list_briefs_by_tenant(
        self,
        db_session: AsyncSession,
        test_user,
    ):
        """Test listing briefs filtered by tenant."""
        # Create two tenants
        tenant1 = TenantFactory.build(name="Tenant 1")
        tenant2 = TenantFactory.build(name="Tenant 2")
        db_session.add_all([tenant1, tenant2])
        await db_session.commit()

        # Create briefs for each tenant
        for i in range(3):
            brief = BriefFactory.build(
                tenant=tenant1,
                created_by=test_user,
                title=f"Tenant1 Brief {i}",
            )
            db_session.add(brief)

        for i in range(2):
            brief = BriefFactory.build(
                tenant=tenant2,
                created_by=test_user,
                title=f"Tenant2 Brief {i}",
            )
            db_session.add(brief)
        await db_session.commit()

        # Get briefs for tenant1
        tenant1_briefs = await crud_briefs.get_by_tenant(
            db_session, tenant_id=tenant1.id
        )

        assert len(tenant1_briefs) == 3
        assert all(b.tenant_id == tenant1.id for b in tenant1_briefs)

    async def test_list_briefs_excludes_deleted(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test that listing briefs excludes soft-deleted ones."""
        # Create briefs
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
        )
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)
        await db_session.refresh(brief2)

        # Soft delete one brief
        await crud_briefs.delete(db_session, id=brief1.id)

        # List should only return non-deleted briefs
        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=test_tenant.id)

        assert len(briefs) == 1
        assert briefs[0].id == brief2.id

    async def test_filter_briefs_by_owner(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test filtering briefs by status."""
        # Create briefs with different statuses
        user2 = UserFactory.build()
        db_session.add(user2)
        await db_session.commit()

        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            status="draft",
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            status="draft",
        )
        brief3 = BriefFactory.build(
            tenant=test_tenant,
            created_by=user2,
            status="completed",
        )
        db_session.add_all([brief1, brief2, brief3])
        await db_session.commit()

        all_briefs = await crud_briefs.get_multi_by_owner(
            db_session, owner_id=test_user.id
        )

        assert len(all_briefs) == 2

    async def test_get_keyword_scoring_weights_brief_not_found(
        self,
        db_session: AsyncSession,
    ):
        """Test that getting weights for non-existent brief raises 404."""
        with pytest.raises(HTTPException) as exc_info:
            await crud_briefs.get_keyword_scoring_weights(db_session, brief_id=99999)
        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Brief not found"

    async def test_get_keyword_scoring_weights_no_metadata(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test returns default weights when brief has no analysis_metadata."""

        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            analysis_metadata=None,
        )
        db_session.add(brief)
        await db_session.commit()

        weights = await crud_briefs.get_keyword_scoring_weights(
            db_session, brief_id=brief.id
        )

        assert weights == settings.KEYWORD_SCORING_WEIGHTS

    async def test_get_keyword_scoring_weights_no_weights_in_metadata(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test returns default weights when metadata lacks keyword_scoring_weights."""

        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            analysis_metadata={"some_other_key": "value"},
        )
        db_session.add(brief)
        await db_session.commit()

        weights = await crud_briefs.get_keyword_scoring_weights(
            db_session, brief_id=brief.id
        )

        # Should return normalized default weights
        expected = settings.KEYWORD_SCORING_WEIGHTS
        expected_normalized = [w / sum(expected) for w in expected]
        assert weights == expected_normalized

    async def test_get_keyword_scoring_weights_with_custom_weights(
        self,
        db_session: AsyncSession,
        test_tenant,
        test_user,
    ):
        """Test returns normalized custom weights from analysis_metadata."""
        custom_weights = [0.1, 0.3, 0.2, 0.2, 0.2]
        brief = BriefFactory.build(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            analysis_metadata={"keyword_scoring_weights": custom_weights},
        )
        db_session.add(brief)
        await db_session.commit()

        weights = await crud_briefs.get_keyword_scoring_weights(
            db_session, brief_id=brief.id
        )

        assert weights == custom_weights
