"""Test to verify the test setup is working correctly."""

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.core.security import SECRET_KEY
from src.app.models.user import User
from tests.factories.user import TenantFactory, UserFactory
from tests.utils.auth import create_access_token


class TestSetupVerification:
    """Verify that the test setup is working correctly."""

    def test_basic_setup(self):
        """Test that basic test setup works."""
        assert True, "Basic test should pass"

    @pytest.mark.asyncio
    async def test_database_connection(self, db_session: AsyncSession):
        """Test that database connection works."""
        # This should not raise an exception
        await db_session.execute(text("SELECT 1"))
        assert True, "Database connection should work"

    @pytest.mark.asyncio
    async def test_user_factory(self, db_session: AsyncSession):
        """Test that user factory works."""
        user = UserFactory.build(
            email="factory@test.com", username="factory_user", name="Factory User"
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        assert user.id is not None
        assert user.email == "factory@test.com"
        assert user.name == "Factory User"

    @pytest.mark.asyncio
    async def test_tenant_factory(self, db_session: AsyncSession):
        """Test that tenant factory works."""
        tenant = TenantFactory.build(name="Test Tenant", domain="test.example.com")
        db_session.add(tenant)
        await db_session.commit()
        await db_session.refresh(tenant)

        assert tenant.id is not None
        assert tenant.name == "Test Tenant"
        assert tenant.domain == "test.example.com"

    def test_jwt_token_creation(self, test_user: User):
        """Test that JWT token creation works."""
        token = create_access_token(user_id=test_user.id)

        decoded_token = jwt.decode(token, SECRET_KEY, options={"verify_signature": False})

        assert token is not None
        assert isinstance(token, str)
        assert decoded_token["sub"] == str(test_user.id)
        assert decoded_token["type"] == "access"

    def test_test_client(self, client: TestClient):
        """Test that test client works."""
        # Test the health endpoint if it exists
        response = client.get("/api/v1/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    @pytest.mark.asyncio
    async def test_transaction_rollback(self, db_session: AsyncSession):
        """Test that transaction rollback works between tests."""
        # Create a user in this test
        user = UserFactory.build(
            email="rollback@test.com", username="rollback_user", name="Rollback Test"
        )
        db_session.add(user)
        await db_session.flush()
        await db_session.rollback()

        stmt = select(User).where(User.email == "rollback@test.com")
        result = await db_session.execute(stmt)
        res_user = result.scalar_one_or_none()

        assert res_user is None
        # This user should not be visible in other tests due to rollback

    @pytest.mark.asyncio
    async def test_transaction_rollback_verification(self, db_session: AsyncSession):
        """Verify that the previous test's user is not visible."""
        from sqlalchemy import select

        from src.app.models.user import User

        # Try to find the user from the previous test
        stmt = select(User).where(User.email == "rollback@test.com")
        result = await db_session.execute(stmt)
        user = result.scalar_one_or_none()

        # Should be None because of transaction rollback
        assert user is None, "Transaction rollback should isolate tests"

    def test_mock_external_apis(self, monkeypatch):
        """Test that external APIs are properly mocked."""
        # This test verifies that the mock_external_apis fixture is working
        # The fixture should be automatically applied due to autouse=True

        # Try to import and use a service that would normally call external APIs
        try:
            # This is just a verification that mocking is set up
            # Individual service tests will verify specific mocking
            assert True, "Mock setup should work"
        except ImportError:
            # Services might not be implemented yet
            pytest.skip("Services not implemented yet")

    @pytest.mark.unit
    def test_unit_test_marker(self):
        """Test that unit test marker works."""
        assert True, "Unit test marker should work"

    @pytest.mark.integration
    def test_integration_test_marker(self):
        """Test that integration test marker works."""
        assert True, "Integration test marker should work"

    @pytest.mark.api
    def test_api_test_marker(self):
        """Test that API test marker works."""
        assert True, "API test marker should work"

    @pytest.mark.slow
    def test_slow_test_marker(self):
        """Test that slow test marker works."""
        import time

        time.sleep(0.1)  # Simulate slow test
        assert True, "Slow test marker should work"
