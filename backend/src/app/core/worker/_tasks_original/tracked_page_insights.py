"""
Worker task for generating AI insights for tracked pages with technical SEO analysis.
"""
from datetime import datetime, UTC
from typing import Dict, Any, Optional
import json

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from sqlalchemy.orm import selectinload
from src.app.core.worker.db import get_db_session
from src.app.models.tracked_page import TrackedPage
from src.app.models.seo import PageSnapshot
from src.app.services.ai_service import AIService, TrackedPageInsightRequest, AIInsightResponse

