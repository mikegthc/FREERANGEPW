"""
Test script to check all our module imports work correctly.
"""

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
    # Import lifecycle first with just the single constant it needs
    from backend.src.app.core.worker.constants import HTTP_TIMEOUT
    from backend.src.app.core.worker.lifecycle import startup, shutdown, on_job_start, on_job_end, _close_service
    print("  Lifecycle functions imported successfully!")
    print()
except Exception as e:
    print(f"Error importing lifecycle: {str(e)}")
    print()

try:
    print("Testing settings import...")
    from backend.src.app.core.worker.settings import WorkerSettings
    print("  WorkerSettings imported successfully!")
    print()
except Exception as e:
    print(f"Error importing settings: {str(e)}")
    print()

print("Import test complete.") 