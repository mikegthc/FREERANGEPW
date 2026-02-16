"""Root test configuration - imports all fixture modules.

This is the main conftest.py that registers all modular fixtures
using pytest_plugins. Each fixture module focuses on a specific domain.
"""

# Register all fixture modules
pytest_plugins = [
    # Core fixtures
    "tests.fixtures.database",
    "tests.fixtures.auth",
    "tests.fixtures.redis",
    "tests.fixtures.services",
    "tests.fixtures.mocks",
    # Model fixtures
    "tests.fixtures.models.briefs",
    "tests.fixtures.models.keywords",
    "tests.fixtures.models.documents",
    "tests.fixtures.models.serp",
    "tests.fixtures.models.snapshots",
    "tests.fixtures.models.keyword_analysis",
]
