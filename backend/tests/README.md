# Test Suite

This directory contains the comprehensive test suite for the AI Marketing Suite backend.

## Structure

```
tests/
├── conftest.py              # Main test configuration and fixtures
├── pytest.ini              # Pytest configuration
├── README.md               # This file
├── utils/                  # Test utilities
│   ├── __init__.py
│   ├── auth.py            # Authentication helpers
│   ├── database.py        # Database test utilities
│   ├── factories.py       # Data factory functions
│   └── helpers.py         # General test helpers
├── api/                   # API endpoint tests
│   ├── __init__.py
│   └── test_keyword_analysis.py
├── services/              # Service layer tests
│   └── test_keyword_service.py
├── core/                  # Core functionality tests
│   └── worker/           # Worker task tests
├── test_auth.py          # Authentication tests
└── test_database.py      # Database model tests
```

## Features

### Test Database Management

- **Temporary Database**: Each test session creates a fresh PostgreSQL database
- **Migrations**: Automatically applies Alembic migrations to test database
- **Transaction Rollback**: Each test runs in a transaction that's rolled back after completion
- **Cleanup**: Test database is automatically dropped after test session

### Authentication Testing

- **JWT Token Generation**: Helper functions for creating valid/expired tokens
- **User/Tenant Creation**: Factory functions for test data
- **Authenticated Client**: Wrapper for making authenticated API requests
- **Permission Testing**: Test different user roles and permissions

### API Testing

- **Test Client**: FastAPI TestClient with dependency overrides
- **Response Helpers**: Utilities for asserting response structure and content
- **Mock External APIs**: All external API calls are mocked by default
- **Rate Limiting**: Disabled for testing

### Database Testing

- **Model Factories**: Easy creation of test data with realistic values
- **Relationship Testing**: Test model relationships and constraints
- **Soft Delete Testing**: Verify soft delete functionality
- **Transaction Testing**: Test database transaction behavior

## Running Tests

### Prerequisites

1. PostgreSQL server running locally
1. Database user with CREATE DATABASE permissions
1. Redis server (or use fake Redis)

### Basic Usage

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_auth.py

# Run specific test class
pytest tests/test_database.py::TestDatabaseModels

# Run specific test method
pytest tests/test_auth.py::TestAuthentication::test_login_success

# Run tests with specific markers
pytest -m "not slow"  # Skip slow tests
pytest -m "unit"      # Only unit tests
pytest -m "api"       # Only API tests
```

### Environment Variables

The test suite uses these environment variables (with defaults):

```bash
# Database (defaults to localhost)
POSTGRES_SERVER=localhost
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_PORT=5432

# Redis (uses fake Redis by default)
REDIS_QUEUE_HOST=localhost
REDIS_QUEUE_PORT=6379

# External APIs (mocked by default)
MOCK_API=true
```

### Test Configuration

Key configuration options in `conftest.py`:

- **test_settings**: Override application settings for testing
- **test_database**: Manages test database lifecycle
- **db_session**: Provides clean database session per test
- **authenticated_client**: Pre-configured client with authentication
- **mock_external_apis**: Automatically mocks external API calls

## Writing Tests

### Basic Test Structure

```python
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.testclient import TestClient

from tests.utils.factories import UserFactory
from tests.utils.helpers import assert_response_success, get_json_response


class TestMyFeature:
    """Test my feature functionality."""

    @pytest.mark.asyncio
    async def test_my_feature(self, db_session: AsyncSession, client: TestClient):
        """Test my feature."""
        # Create test data
        user = await UserFactory.create(db_session, email="test@example.com")

        # Make API request
        response = client.get(f"/api/v1/users/{user.id}")

        # Assert response
        assert_response_success(response)
        data = get_json_response(response)
        assert data["email"] == "test@example.com"
```

### Database Tests

```python
@pytest.mark.asyncio
async def test_database_model(self, db_session: AsyncSession):
    """Test database model."""
    user = await UserFactory.create(db_session, name="Test User")

    assert user.id is not None
    assert user.name == "Test User"
    assert user.created_at is not None
```

### API Tests

```python
@pytest.mark.asyncio
async def test_api_endpoint(self, authenticated_client):
    """Test API endpoint with authentication."""
    payload = {"title": "Test", "description": "Test description"}

    response = authenticated_client.post("/api/v1/items", json=payload)

    data = get_json_response(response)
    assert data["title"] == payload["title"]
```

### Service Tests

```python
@pytest.mark.asyncio
async def test_service_method(self, db_session: AsyncSession):
    """Test service method."""
    from src.app.services.my_service import MyService

    service = MyService()
    result = await service.process_data("test input")

    assert result is not None
    assert "processed" in result
```

## Best Practices

1. **Use Factories**: Create test data using factory functions rather than manual model creation
1. **Test Isolation**: Each test should be independent and not rely on other tests
1. **Mock External APIs**: Always mock external API calls to ensure reliable tests
1. **Use Markers**: Mark tests appropriately (unit, integration, slow, etc.)
1. **Descriptive Names**: Use clear, descriptive test method names
1. **Test Edge Cases**: Test both happy path and error conditions
1. **Database Cleanup**: Rely on transaction rollback rather than manual cleanup
1. **Async/Await**: Use async/await properly for database and service tests

## Troubleshooting

### Database Connection Issues

- Ensure PostgreSQL is running
- Check database credentials in environment variables
- Verify user has CREATE DATABASE permissions

### Import Errors

- Make sure you're running tests from the backend directory
- Check that all dependencies are installed (`poetry install`)
- Verify Python path includes the src directory

### Slow Tests

- Use `-m "not slow"` to skip slow tests during development
- Consider mocking external services if tests are slow
- Check database connection settings

### Test Failures

- Use `-v` flag for verbose output
- Check test database state with `--pdb` for debugging
- Verify test isolation by running individual tests

## Contributing

When adding new tests:

1. Follow the existing structure and naming conventions
1. Add appropriate markers for test categorization
1. Include both positive and negative test cases
1. Update this README if adding new test utilities
1. Ensure tests are fast and reliable
