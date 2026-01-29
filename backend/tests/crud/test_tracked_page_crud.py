"""Tests for TrackedPageCRUD operations.

This module tests the TrackedPage repository layer including create, get_by_tenant, get_by_tenant_and_id, and get_by_url
operations.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.crud.tracked_page import crud_tracked_pages
from src.app.models.tenant import Tenant
from src.app.models.tracked_page import TrackedPage
from tests.factories.tracked_page import TrackedPageFactory
from tests.factories.user import TenantFactory

# @pytest.mark.asyncio
# @pytest.mark.crud
# class TestTrackedPageCRUDCreate:
#     """Tests for TrackedPageCRUD.create() method."""

#     async def test_create_success(
#         self,
#         db_session: AsyncSession,
#         test_tenant: Tenant,
#     ) -> None:
#         """Test successful tracked page creation."""
#         page_data = TrackedPageCreate(
#             tenant_id=test_tenant.id,
#             main_url="https://example.com/test-page",
#             language=LanguageEnum.DE,
#             page_type=PageType.ARTICLE,
#         )
#         result = await crud_tracked_pages.create(db_session, obj_in=page_data)

#         assert result is not None
#         assert result.id is not None
#         assert result.tenant_id == test_tenant.id
#         assert result.main_url == "https://example.com/test-page"
#         assert result.language == LanguageEnum.DE
#         assert result.page_type == PageType.ARTICLE
#         assert result.status == PageStatus.ACTIVE
#         assert result.is_deleted is False

#     async def test_create_nonexistent_tenant_fails(
#         self,
#         db_session: AsyncSession,
#     ) -> None:
#         """Test that creation with nonexistent tenant raises HTTPException 404."""
#         page_data = TrackedPageCreate(
#             tenant_id=99999,
#             main_url="https://example.com/orphan-page",
#             language=LanguageEnum.DE,
#             page_type=PageType.ARTICLE,
#         )

#         with pytest.raises(HTTPException) as exc_info:
#             await crud_tracked_pages.create(db_session, obj_in=page_data)

#         assert exc_info.value.status_code == 404
#         assert exc_info.value.detail == "Tenant not found"

#     async def test_create_minimal_fields(
#         self,
#         db_session: AsyncSession,
#         test_tenant: Tenant,
#     ) -> None:
#         """Test creation with only required fields."""
#         page_data = TrackedPageCreate(
#             tenant_id=test_tenant.id,
#             main_url="https://example.com/minimal",
#             language=LanguageEnum.EN,
#             page_type=PageType.PRODUCT,
#         )

#         result = await crud_tracked_pages.create(db_session, obj_in=page_data)

#         assert result is not None
#         assert result.title is None
#         assert result.description is None
#         assert result.kpi_data is None

#     async def test_create_with_all_optional_fields(
#         self,
#         db_session: AsyncSession,
#         test_tenant: Tenant,
#     ) -> None:
#         """Test creation with all optional fields populated."""
#         page_data = TrackedPageCreate(
#             tenant_id=test_tenant.id,
#             main_url="https://example.com/full-page",
#             language=LanguageEnum.DE,
#             page_type=PageType.ARTICLE,
#             status=PageStatus.INACTIVE,
#             title="Full Test Page",
#             description="A comprehensive test page with all fields",
#             kpi_data={"organic_traffic": 1000, "bounce_rate": 45.5},
#         )

#         result = await crud_tracked_pages.create(db_session, obj_in=page_data)

#         assert result is not None
#         assert result.title == "Full Test Page"
#         assert result.description == "A comprehensive test page with all fields"
#         assert result.kpi_data == {"organic_traffic": 1000, "bounce_rate": 45.5}
#         assert result.status == PageStatus.INACTIVE


@pytest.mark.asyncio
@pytest.mark.crud
class TestTrackedPageCRUDGetByTenant:
    """Tests for TrackedPageCRUD.get_by_tenant() method."""

    async def test_get_by_tenant_returns_pages(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_tenant returns tracked pages for the tenant."""
        # Create multiple tracked pages
        for i in range(3):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                main_url=f"https://example.com/page-{i}",
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        result = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert len(result) == 3
        assert all(page.tenant_id == test_tenant.id for page in result)

    async def test_get_by_tenant_respects_pagination(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_tenant respects skip and limit parameters."""
        # Create 5 tracked pages
        for i in range(5):
            page = TrackedPageFactory.build(
                tenant=test_tenant,
                main_url=f"https://example.com/paginated-{i}",
                document=None,
            )
            db_session.add(page)
        await db_session.commit()

        # Test limit
        result_limited = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id, limit=2
        )
        assert len(result_limited) == 2

        # Test skip
        result_skipped = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id, skip=3, limit=10
        )
        assert len(result_skipped) == 2

    async def test_get_by_tenant_excludes_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_tenant excludes soft-deleted pages."""
        # Create active page
        active_page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/active",
            is_deleted=False,
            document=None,
        )
        # Create soft-deleted page
        deleted_page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/deleted",
            is_deleted=True,
            document=None,
        )
        db_session.add_all([active_page, deleted_page])
        await db_session.commit()

        result = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert len(result) == 1
        assert result[0].main_url == "https://example.com/active"

    async def test_get_by_tenant_excludes_other_tenants(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_tenant only returns pages for the specified tenant."""
        # Create another tenant
        other_tenant = TenantFactory.build(name="Other Tenant")
        db_session.add(other_tenant)
        await db_session.commit()

        # Create pages for both tenants
        page1 = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/tenant1-page",
            document=None,
        )
        page2 = TrackedPageFactory.build(
            tenant=other_tenant,
            main_url="https://example.com/tenant2-page",
            document=None,
        )
        db_session.add_all([page1, page2])
        await db_session.commit()

        result = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert len(result) == 1
        assert result[0].tenant_id == test_tenant.id

    async def test_get_by_tenant_empty_result(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that get_by_tenant returns empty list when no pages exist."""
        result = await crud_tracked_pages.get_by_tenant(
            db_session, tenant_id=test_tenant.id
        )

        assert result == []


@pytest.mark.asyncio
@pytest.mark.crud
class TestTrackedPageCRUDGetByTenantAndId:
    """Tests for TrackedPageCRUD.get_by_tenant_and_id() method."""

    async def test_get_by_tenant_and_id_success(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test successful retrieval by tenant and ID."""
        result = await crud_tracked_pages.get_by_tenant_and_id(
            db_session,
            tenant_id=test_tracked_page.tenant_id,
            id=test_tracked_page.id,
        )

        assert result is not None
        assert result.id == test_tracked_page.id
        assert result.tenant_id == test_tracked_page.tenant_id

    async def test_get_by_tenant_and_id_wrong_tenant(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that wrong tenant returns None."""
        # Create another tenant
        other_tenant = TenantFactory.build(name="Wrong Tenant")
        db_session.add(other_tenant)
        await db_session.commit()

        result = await crud_tracked_pages.get_by_tenant_and_id(
            db_session,
            tenant_id=other_tenant.id,
            id=test_tracked_page.id,
        )

        assert result is None

    async def test_get_by_tenant_and_id_nonexistent(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that nonexistent ID returns None."""
        result = await crud_tracked_pages.get_by_tenant_and_id(
            db_session,
            tenant_id=test_tenant.id,
            id=0,
        )

        assert result is None

    async def test_get_by_tenant_and_id_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that soft-deleted page returns None."""
        deleted_page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/soft-deleted",
            is_deleted=True,
            document=None,
        )
        db_session.add(deleted_page)
        await db_session.commit()
        await db_session.refresh(deleted_page)

        result = await crud_tracked_pages.get_by_tenant_and_id(
            db_session,
            tenant_id=test_tenant.id,
            id=deleted_page.id,
        )

        assert result is None

    async def test_get_by_tenant_and_id_returns_none_not_exception(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that invalid combinations return None, not raise exception."""
        # This test verifies the method's contract of returning None
        result = await crud_tracked_pages.get_by_tenant_and_id(
            db_session,
            tenant_id=test_tenant.id,
            id=0,
        )

        assert result is None


@pytest.mark.asyncio
@pytest.mark.crud
class TestTrackedPageCRUDGetByUrl:
    """Tests for TrackedPageCRUD.get_by_url() method."""

    async def test_get_by_url_success(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test successful retrieval by URL and tenant."""
        result = await crud_tracked_pages.get_by_url(
            db_session,
            url=test_tracked_page.main_url,
            tenant_id=test_tracked_page.tenant_id,
        )

        assert result is not None
        assert result.id == test_tracked_page.id
        assert result.main_url == test_tracked_page.main_url

    async def test_get_by_url_wrong_tenant(
        self,
        db_session: AsyncSession,
        test_tracked_page: TrackedPage,
    ) -> None:
        """Test that wrong tenant returns None."""
        # Create another tenant
        other_tenant = TenantFactory.build(name="URL Test Tenant")
        db_session.add(other_tenant)
        await db_session.commit()

        result = await crud_tracked_pages.get_by_url(
            db_session,
            url=test_tracked_page.main_url,
            tenant_id=other_tenant.id,
        )

        assert result is None

    async def test_get_by_url_nonexistent(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that nonexistent URL returns None."""
        result = await crud_tracked_pages.get_by_url(
            db_session,
            url="https://nonexistent.com/page",
            tenant_id=test_tenant.id,
        )

        assert result is None

    async def test_get_by_url_soft_deleted(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that soft-deleted page returns None."""
        deleted_page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/deleted-by-url",
            is_deleted=True,
            document=None,
        )
        db_session.add(deleted_page)
        await db_session.commit()

        result = await crud_tracked_pages.get_by_url(
            db_session,
            url="https://example.com/deleted-by-url",
            tenant_id=test_tenant.id,
        )

        assert result is None

    async def test_get_by_url_case_sensitive(
        self,
        db_session: AsyncSession,
        test_tenant: Tenant,
    ) -> None:
        """Test that URL matching is case-sensitive."""
        page = TrackedPageFactory.build(
            tenant=test_tenant,
            main_url="https://example.com/CaseSensitive",
            document=None,
        )
        db_session.add(page)
        await db_session.commit()

        # Exact case should match
        result_exact = await crud_tracked_pages.get_by_url(
            db_session,
            url="https://example.com/CaseSensitive",
            tenant_id=test_tenant.id,
        )
        assert result_exact is not None

        # Different case should not match
        result_lower = await crud_tracked_pages.get_by_url(
            db_session,
            url="https://example.com/casesensitive",
            tenant_id=test_tenant.id,
        )
        assert result_lower is None
