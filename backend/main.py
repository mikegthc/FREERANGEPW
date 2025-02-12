import sys
from pathlib import Path

# Add both the backend and src directories to the Python path
backend_path = str(Path(__file__).parent)
sys.path.insert(0, backend_path)

from src.app.main import app

# This file just re-exports the app from src.app.main
# This allows us to run uvicorn main:app from the backend directory
# while keeping our src/app structure intact 