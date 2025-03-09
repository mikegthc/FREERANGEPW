"""
This is a very minimal script to test that our imports work properly.
"""

import sys
# Add the backend directory to the Python path
sys.path.insert(0, './backend')

# Try to import our constants
print("Importing constants...")
from src.app.core.worker.constants import HTTP_TIMEOUT
print(f"HTTP_TIMEOUT = {HTTP_TIMEOUT}")

# Try to import the lifecycle module
try:
    print("\nImporting lifecycle.startup...")
    from src.app.core.worker.lifecycle import startup
    print("Successfully imported lifecycle.startup")
except ImportError as e:
    print(f"Error importing lifecycle: {e}")

print("\nImport test complete!") 