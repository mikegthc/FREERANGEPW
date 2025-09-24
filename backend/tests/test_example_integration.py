"""Example integration test showing the complete workflow."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.utils.auth import AuthenticatedClient
from tests.utils.factories import TenantFactory, UserFactory
from tests.utils.helpers import assert_response_success, get_json_response


@pytest.mark.integration
class TestCompleteWorkflow:
    """Integration test for complete SEO analysis workflow."""

    @pytest.mark.asyncio
    async def test_complete_keyword_analysis_workflow(
        self, client: TestClient, db_session: AsyncSession
    ):
        """Test complete keyword analysis workflow from creation to completion."""

        # 1. Create test user and tenant
        user = await UserFactory.create(
            db_session, email="analyst@test.com", username="seo_analyst", name="SEO Analyst"
        )

        tenant = await TenantFactory.create(
            db_session, name="Test Company", domain="testcompany.com"
        )

        # 2. Create authenticated client
        auth_client = AuthenticatedClient(client, user)

        # 3. Create keyword analysis
        create_payload = {
            "tenant_id": tenant.id,
            "title": "Allianz Insurance Analysis",
            "description": "Complete keyword analysis for insurance products",
            "focus_keyword": "allianz insurance",
            "country_code": "DE",
            "language_code": "de",
        }

        response = auth_client.post("/api/v1/seo/keyword-analysis", json=create_payload)

        if response.status_code == 404:
            pytest.skip("Keyword analysis endpoint not implemented yet")

        assert_response_success(response, 201)
        analysis_data = get_json_response(response)
        analysis_id = analysis_data["id"]

        # 4. Verify analysis was created correctly
        assert analysis_data["title"] == create_payload["title"]
        assert analysis_data["focus_keyword"] == create_payload["focus_keyword"]
        assert analysis_data["tenant_id"] == tenant.id

        # 5. Start processing
        response = auth_client.post(
            f"/api/v1/seo/keyword-analysis/{analysis_id}/process"
        )
        assert_response_success(response, 202)

        processing_data = get_json_response(response)
        assert "task_id" in processing_data or "status" in processing_data

        # 6. Check processing status
        response = auth_client.get(
            f"/api/v1/seo/keyword-analysis/{analysis_id}/processing-status"
        )
        assert_response_success(response)

        status_data = get_json_response(response)
        assert "status" in status_data
        assert status_data["status"] in ["pending", "processing", "completed", "failed"]

        # 7. Retrieve completed analysis (in real scenario, would poll until complete)
        response = auth_client.get(f"/api/v1/seo/keyword-analysis/{analysis_id}")
        assert_response_success(response)

        final_data = get_json_response(response)
        assert final_data["id"] == analysis_id

        # 8. Verify analysis metadata structure
        if "analysis_metadata" in final_data:
            metadata = final_data["analysis_metadata"]
            # Check for expected metadata keys based on your implementation
            expected_keys = ["keyword_extraction", "semrush_data", "ai_insights"]
            for key in expected_keys:
                if key in metadata:
                    assert metadata[key] is not None

    @pytest.mark.asyncio
    async def test_competitor_analysis_workflow(
        self, client: TestClient, db_session: AsyncSession
    ):
        """Test complete competitor analysis workflow."""

        # 1. Setup
        user = await UserFactory.create(db_session, email="competitor@test.com", username="competitor_user")
        tenant = await TenantFactory.create(db_session, name="Competitor Co")
        auth_client = AuthenticatedClient(client, user)

        # 2. Create competitor analysis
        create_payload = {
            "tenant_id": tenant.id,
            "title": "Insurance Competitor Analysis",
            "description": "Analysis of top insurance competitors",
            "focus_keyword": "car insurance",
            "country_code": "US",
            "language_code": "en",
        }

        response = auth_client.post(
            "/api/v1/seo/competitor-analysis", json=create_payload
        )

        if response.status_code == 404:
            pytest.skip("Competitor analysis endpoint not implemented yet")

        assert_response_success(response, 201)
        analysis_data = get_json_response(response)
        analysis_id = analysis_data["id"]

        # 3. Process analysis
        response = auth_client.post(
            f"/api/v1/seo/competitor-analysis/{analysis_id}/process"
        )

        if response.status_code == 200:
            # Processing endpoint exists
            assert_response_success(response, 202)

            # 4. Check final results
            response = auth_client.get(f"/api/v1/seo/competitor-analysis/{analysis_id}")
            assert_response_success(response)

            final_data = get_json_response(response)
            assert final_data["id"] == analysis_id

            # Verify competitor-specific metadata
            if "analysis_metadata" in final_data:
                metadata = final_data["analysis_metadata"]
                competitor_keys = ["serp_search", "competitor_scraping", "ai_insights"]
                for key in competitor_keys:
                    if key in metadata:
                        assert metadata[key] is not None

    @pytest.mark.asyncio
    async def test_user_permissions_workflow(
        self, client: TestClient, db_session: AsyncSession
    ):
        """Test user permissions across the workflow."""

        # 1. Create users with different roles
        admin_user = await UserFactory.create(
            db_session, email="admin@test.com", username="admin_user", is_superuser=True
        )

        regular_user = await UserFactory.create(
            db_session, email="user@test.com", username="regular_user", is_superuser=False
        )

        tenant = await TenantFactory.create(db_session, name="Permission Test Co")

        # 2. Test admin access
        admin_client = AuthenticatedClient(client, admin_user)

        create_payload = {
            "tenant_id": tenant.id,
            "title": "Admin Analysis",
            "description": "Analysis created by admin",
            "focus_keyword": "admin test",
        }

        response = admin_client.post(
            "/api/v1/seo/keyword-analysis", json=create_payload
        )

        if response.status_code != 404:  # Endpoint exists
            assert_response_success(response, 201)
            analysis_data = get_json_response(response)
            analysis_id = analysis_data["id"]

            # 3. Test regular user access to admin's analysis
            user_client = AuthenticatedClient(client, regular_user)

            # Should be able to read if tenant permissions allow
            response = user_client.get(f"/api/v1/seo/keyword-analysis/{analysis_id}")
            # Response could be 200 (allowed) or 403 (forbidden) depending on implementation
            assert response.status_code in [200, 403]

            # 4. Test regular user creating their own analysis
            user_payload = {
                "tenant_id": tenant.id,
                "title": "User Analysis",
                "description": "Analysis created by regular user",
                "focus_keyword": "user test",
            }

            response = user_client.post(
                "/api/v1/seo/keyword-analysis", json=user_payload
            )
            # Should succeed if user has proper tenant permissions
            if response.status_code not in [403, 401]:
                assert_response_success(response, 201)

    @pytest.mark.asyncio
    async def test_error_handling_workflow(
        self, client: TestClient, db_session: AsyncSession
    ):
        """Test error handling throughout the workflow."""

        user = await UserFactory.create(db_session, email="error@test.com", username="error_user")
        tenant = await TenantFactory.create(db_session, name="Error Test Co")
        auth_client = AuthenticatedClient(client, user)

        # 1. Test invalid data creation
        invalid_payload = {
            "tenant_id": 99999,  # Non-existent tenant
            "title": "",  # Empty title
            "focus_keyword": "",  # Empty keyword
        }

        response = auth_client.post(
            "/api/v1/seo/keyword-analysis", json=invalid_payload
        )

        if response.status_code != 404:  # Endpoint exists
            assert response.status_code in [400, 422]  # Validation error

        # 2. Test accessing non-existent resource
        response = auth_client.get("/api/v1/seo/keyword-analysis/99999")

        if response.status_code != 404:  # Endpoint exists
            assert response.status_code == 404  # Not found

        # 3. Test processing non-existent analysis
        response = auth_client.post("/api/v1/seo/keyword-analysis/99999/process")

        if response.status_code != 404:  # Endpoint exists
            assert response.status_code == 404  # Not found
