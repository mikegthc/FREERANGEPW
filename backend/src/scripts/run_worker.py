#!/usr/bin/env python3
import sys
from pathlib import Path

# Add the project root to Python path
project_root = str(Path(__file__).parent.parent.parent)
sys.path.insert(0, project_root)

from arq.worker import run_worker
from src.app.core.worker.settings import WorkerSettings

if __name__ == "__main__":
    run_worker(WorkerSettings) 