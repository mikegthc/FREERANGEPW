"""
Worker task for generating AI insights for competitor snapshots related to a brief.
"""
from typing import Dict, Any, Optional
import json

from arq import Worker
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from src.app.core.worker.db import get_db_session
from src.app.models.serp import BriefCompetitor, CompetitorPage, CompetitorSnapshot
from src.app.models.seo import Brief
from src.app.services.ai_service import AIService, CompetitorInsightRequest

