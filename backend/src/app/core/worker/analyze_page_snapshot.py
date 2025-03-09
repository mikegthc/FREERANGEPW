"""
Worker task for analyzing page snapshots.
"""
from datetime import datetime, UTC
from typing import Dict, Any, Optional

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.seo import PageSnapshot
from src.app.core.worker.utils import get_deterministic_job_id
from src.app.core.content_analyzer import ContentAnalyzer

