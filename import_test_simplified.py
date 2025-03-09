"""
Simplified test script to check imports without external dependencies.
We'll mock the external dependencies to check just our module structure.
"""

import sys
import types
import unittest.mock as mock

# Mock dependencies
sys.modules['httpx'] = types.ModuleType('httpx')
sys.modules['httpx'].Timeout = mock.MagicMock()
sys.modules['httpx'].Limits = mock.MagicMock()
sys.modules['httpx'].AsyncClient = mock.MagicMock()

sys.modules['loguru'] = types.ModuleType('loguru')
sys.modules['loguru'].logger = mock.MagicMock()

sys.modules['arq'] = types.ModuleType('arq')
sys.modules['arq.connections'] = types.ModuleType('arq.connections')
sys.modules['arq.connections'].RedisSettings = mock.MagicMock
sys.modules['arq.connections'].create_pool = mock.AsyncMock()
sys.modules['arq.worker'] = types.ModuleType('arq.worker')
sys.modules['arq.worker'].Worker = object

# Mock backend modules
sys.modules['src.app.core.config'] = types.ModuleType('src.app.core.config')
sys.modules['src.app.core.config'].settings = mock.MagicMock()

sys.modules['src.app.services.ai_service'] = types.ModuleType('src.app.services.ai_service')
sys.modules['src.app.services.ai_service'].AIService = mock.MagicMock()

sys.modules['src.app.services.serp_service'] = types.ModuleType('src.app.services.serp_service')
sys.modules['src.app.services.serp_service'].SerpService = mock.MagicMock()

sys.modules['src.app.services.firecrawl'] = types.ModuleType('src.app.services.firecrawl')
sys.modules['src.app.services.firecrawl'].FirecrawlService = mock.MagicMock()

sys.modules['src.app.services.semrush_service'] = types.ModuleType('src.app.services.semrush_service')
sys.modules['src.app.services.semrush_service'].SemrushService = mock.MagicMock()

sys.modules['src.app.core.redis_pool'] = types.ModuleType('src.app.core.redis_pool')
sys.modules['src.app.core.redis_pool'].get_arq_redis = mock.MagicMock()
sys.modules['src.app.core.redis_pool'].close_redis_connections = mock.MagicMock()

# Mock task modules
task_modules = [
    'src.app.core.worker.tasks.orchestrator',
    'src.app.core.worker.tasks.serp_tasks',
    'src.app.core.worker.tasks.competitor_tasks',
    'src.app.core.worker.tasks.page_analysis_tasks',
    'src.app.core.worker.tasks.tracked_page_tasks',
    'src.app.core.worker.tasks.brief_tasks',
    'src.app.core.worker.tasks.keyword_tasks',
    'src.app.core.worker.tasks.performance_tasks',
    'src.app.core.worker.tasks.insights_tasks'
]

for module_name in task_modules:
    sys.modules[module_name] = types.ModuleType(module_name)
    # Add some mock function
    setattr(sys.modules[module_name], 'mock_function', mock.MagicMock())

# Now test our imports
try:
    print("Testing imports from constants...")
    from backend.src.app.core.worker.constants import (
        JOB_TIMEOUT, HTTP_TIMEOUT, MAX_RETRIES
    )
    print(f"  JOB_TIMEOUT: {JOB_TIMEOUT}")
    print(f"  HTTP_TIMEOUT: {HTTP_TIMEOUT}")
    print(f"  MAX_RETRIES: {MAX_RETRIES}")
    print("Constants import successful!")
    print()
except Exception as e:
    print(f"Error importing constants: {str(e)}")
    print()

try:
    print("Testing lifecycle import...")
    from backend.src.app.core.worker.lifecycle import startup, shutdown, on_job_start, on_job_end
    print("  Lifecycle functions imported successfully!")
    print("  Functions exist:", callable(startup), callable(shutdown), callable(on_job_start), callable(on_job_end))
    print()
except Exception as e:
    print(f"Error importing lifecycle: {str(e)}")
    import traceback
    traceback.print_exc()
    print()

try:
    print("Testing settings import...")
    # Import constants first to avoid circular import
    from backend.src.app.core.worker.constants import JOB_TIMEOUT, HTTP_TIMEOUT
    from backend.src.app.core.worker.settings import WorkerSettings
    print("  WorkerSettings imported successfully!")
    print("  WorkerSettings.redis_settings exists:", hasattr(WorkerSettings, 'redis_settings'))
    print("  WorkerSettings.on_startup exists:", hasattr(WorkerSettings, 'on_startup'))
    print("  WorkerSettings.on_shutdown exists:", hasattr(WorkerSettings, 'on_shutdown'))
    print()
except Exception as e:
    print(f"Error importing settings: {str(e)}")
    import traceback
    traceback.print_exc()
    print()

print("Import test complete.") 