"""Tests for CRUD operations in seo.py.

This module tests the TenantCRUD and BriefCRUD classes defined in src/app/crud/seo.py.
Note: There's a separate crud_briefs in src/app/crud/brief.py tested in test_brief_crud.py.
"""

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.config import settings
from src.app.crud.seo import crud_briefs, crud_tenants
from src.app.models.enums import CountryEnum, LanguageEnum, PageStatus, PageType
from src.app.models.seo import Brief
from src.app.models.tenant import Tenant
from src.app.models.user import User
from src.app.schemas.seo import BriefCreateDB
from tests.factories import BriefFactory, TenantFactory


@pytest.mark.asyncio
@pytest.mark.crud
class TestTenantCRUDGetByName:
    """Tests for TenantCRUD.get_by_name() method."""

    async def test_get_by_name_existing_tenant(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_name returns existing tenant."""
        result = await crud_tenants.get_by_name(db_session, name=test_tenant.name)

        assert result is not None
        assert result.id == test_tenant.id
        assert result.name == test_tenant.name

    async def test_get_by_name_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_name returns None when tenant not found."""
        result = await crud_tenants.get_by_name(db_session, name="nonexistent-tenant-name")

        assert result is None

    async def test_get_by_name_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_name excludes soft-deleted tenants."""
        tenant = TenantFactory.build(name="soft-deleted-tenant")
        db_session.add(tenant)
        await db_session.commit()
        await db_session.refresh(tenant)

        # Soft delete the tenant
        tenant.is_deleted = True
        await db_session.commit()

        result = await crud_tenants.get_by_name(db_session, name="soft-deleted-tenant")

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestTenantCRUDGetByDomain:
    """Tests for TenantCRUD.get_by_domain() method."""

    async def test_get_by_domain_existing_tenant(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_domain returns existing tenant."""
        tenant = TenantFactory.build(domain="unique-test-domain.com")
        db_session.add(tenant)
        await db_session.commit()
        await db_session.refresh(tenant)

        result = await crud_tenants.get_by_domain(db_session, domain="unique-test-domain.com")

        assert result is not None
        assert result.id == tenant.id
        assert result.domain == "unique-test-domain.com"

    async def test_get_by_domain_nonexistent_returns_none(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_domain returns None when domain not found."""
        result = await crud_tenants.get_by_domain(db_session, domain="nonexistent-domain.com")

        assert result is None

    async def test_get_by_domain_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_domain excludes soft-deleted tenants."""
        tenant = TenantFactory.build(domain="deleted-domain.com")
        db_session.add(tenant)
        await db_session.commit()
        await db_session.refresh(tenant)

        # Soft delete the tenant
        tenant.is_deleted = True
        await db_session.commit()

        result = await crud_tenants.get_by_domain(db_session, domain="deleted-domain.com")

        assert result is None

    async def test_get_by_domain_null_domain(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_domain handles None domain correctly."""
        # Create tenant without domain
        tenant = TenantFactory.build(domain=None)
        db_session.add(tenant)
        await db_session.commit()

        # Searching for None domain should find tenants with null domain
        result = await crud_tenants.get_by_domain(db_session, domain=None)

        # The query uses == which matches NULL in SQLAlchemy
        assert result is not None
        assert result.domain is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestSeoBriefCRUDCreate:
    """Tests for seo.py BriefCRUD.create() method."""

    async def test_create_brief_success(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test successful brief creation with valid tenant."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Test SEO Brief",
            focus_keyword="test keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert brief.id is not None
        assert brief.title == "Test SEO Brief"
        assert brief.focus_keyword == "test keyword"
        assert brief.tenant_id == test_tenant.id
        assert brief.country == CountryEnum.DE
        assert brief.language == LanguageEnum.DE

    async def test_create_brief_with_url_creates_tracked_page(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that providing URL creates associated TrackedPage."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Brief with URL",
            focus_keyword="url keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            url="https://example.com/test-page",
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert len(brief.tracked_pages) == 1

        tracked_page = brief.tracked_pages[0]
        assert tracked_page.main_url == "https://example.com/test-page"
        assert tracked_page.document_id == brief.id
        assert tracked_page.tenant_id == test_tenant.id
        assert tracked_page.language == brief.language
        assert tracked_page.page_type == PageType.LANDING
        assert tracked_page.status == PageStatus.ACTIVE

    async def test_create_brief_without_url_no_tracked_page(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that brief without URL has no tracked pages."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Brief without URL",
            focus_keyword="no url keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            url=None,
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert len(brief.tracked_pages) == 0

    async def test_create_brief_sets_keyword_scoring_weights(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that create sets keyword_scoring_weights in analysis_metadata."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Brief with Scoring Weights",
            focus_keyword="scoring keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert brief.analysis_metadata is not None
        assert "keyword_scoring_weights" in brief.analysis_metadata
        assert brief.analysis_metadata["keyword_scoring_weights"] == settings.KEYWORD_SCORING_WEIGHTS

    async def test_create_brief_invalid_tenant_raises_404(
        self,
        db_session: AsyncSession,
        test_user: User,
    ) -> None:
        """Test that creating brief with non-existent tenant raises HTTPException 404."""
        brief_data = BriefCreateDB(
            tenant_id=99999,  # Non-existent tenant
            created_by_id=test_user.id,
            title="Brief with Invalid Tenant",
            focus_keyword="invalid tenant keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        with pytest.raises(HTTPException) as exc_info:
            await crud_briefs.create(db_session, obj_in=brief_data)

        assert exc_info.value.status_code == 404
        assert exc_info.value.detail == "Tenant not found"

    async def test_create_brief_sets_utc_timestamps(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that create sets created_at and updated_at with UTC timezone."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Brief with Timestamps",
            focus_keyword="timestamp keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        assert brief is not None
        assert brief.created_at is not None
        assert brief.updated_at is not None
        # Both timestamps should be set to the same time during creation
        assert brief.created_at == brief.updated_at

    async def test_create_brief_eager_loads_tracked_pages(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that returned brief has tracked_pages relationship loaded."""
        brief_data = BriefCreateDB(
            tenant_id=test_tenant.id,
            created_by_id=test_user.id,
            title="Brief for Eager Loading Test",
            focus_keyword="eager load keyword",
            country=CountryEnum.DE,
            language=LanguageEnum.DE,
            url="https://example.com/eager-load",
        )

        brief = await crud_briefs.create(db_session, obj_in=brief_data)

        # Should be able to access tracked_pages without triggering additional queries
        # (because of selectinload in the create method)
        assert brief.tracked_pages is not None
        assert isinstance(brief.tracked_pages, list)
        assert len(brief.tracked_pages) == 1


@pytest.mark.asyncio
@pytest.mark.crud
class TestSeoBriefCRUDGetByTenant:
    """Tests for seo.py BriefCRUD.get_by_tenant() method."""

    async def test_get_by_tenant_returns_briefs(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that get_by_tenant returns briefs for specified tenant."""
        # Create multiple briefs for the tenant
        for i in range(3):
            brief = BriefFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Tenant Brief {i}",
            )
            db_session.add(brief)
        await db_session.commit()

        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=test_tenant.id)

        assert len(briefs) == 3
        assert all(b.tenant_id == test_tenant.id for b in briefs)

    async def test_get_by_tenant_empty_list_no_briefs(
        self,
        db_session: AsyncSession,
    ) -> None:
        """Test that get_by_tenant returns empty list when no briefs exist."""
        # Create a tenant without any briefs
        tenant = TenantFactory.build(name="Empty Tenant")
        db_session.add(tenant)
        await db_session.commit()
        await db_session.refresh(tenant)

        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=tenant.id)

        assert briefs == []
        assert len(briefs) == 0

    async def test_get_by_tenant_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that get_by_tenant excludes soft-deleted briefs."""
        # Create two briefs
        brief1 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Active Brief",
        )
        brief2 = BriefFactory.build(
            tenant=test_tenant,
            created_by=test_user,
            title="Deleted Brief",
        )
        db_session.add_all([brief1, brief2])
        await db_session.commit()
        await db_session.refresh(brief1)
        await db_session.refresh(brief2)

        # Soft delete one brief
        brief2.is_deleted = True
        await db_session.commit()

        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=test_tenant.id)

        assert len(briefs) == 1
        assert briefs[0].id == brief1.id
        assert briefs[0].title == "Active Brief"

    async def test_get_by_tenant_pagination_skip(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that skip parameter works correctly."""
        # Create 5 briefs
        for i in range(5):
            brief = BriefFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Brief {i}",
            )
            db_session.add(brief)
        await db_session.commit()

        # Skip first 2 briefs
        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=test_tenant.id, skip=2)

        assert len(briefs) == 3

    async def test_get_by_tenant_pagination_limit(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
        test_user: User,
    ) -> None:
        """Test that limit parameter works correctly."""
        # Create 5 briefs
        for i in range(5):
            brief = BriefFactory.build(
                tenant=test_tenant,
                created_by=test_user,
                title=f"Brief {i}",
            )
            db_session.add(brief)
        await db_session.commit()

        # Limit to 2 briefs
        briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=test_tenant.id, limit=2)

        assert len(briefs) == 2

    async def test_get_by_tenant_filters_other_tenants(
        self,
        db_session: AsyncSession,
        test_user: User,
    ) -> None:
        """Test that get_by_tenant only returns briefs for the specified tenant."""
        # Create two tenants
        tenant1 = TenantFactory.build(name="Tenant One")
        tenant2 = TenantFactory.build(name="Tenant Two")
        db_session.add_all([tenant1, tenant2])
        await db_session.commit()
        await db_session.refresh(tenant1)
        await db_session.refresh(tenant2)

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

        # Get briefs for tenant1 only
        tenant1_briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=tenant1.id)

        assert len(tenant1_briefs) == 3
        assert all(b.tenant_id == tenant1.id for b in tenant1_briefs)

        # Get briefs for tenant2 only
        tenant2_briefs = await crud_briefs.get_by_tenant(db_session, tenant_id=tenant2.id)

        assert len(tenant2_briefs) == 2
        assert all(b.tenant_id == tenant2.id for b in tenant2_briefs)
