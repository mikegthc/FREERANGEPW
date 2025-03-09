import asyncio
import re
from datetime import UTC, datetime
from typing import Any

import numpy as np
from arq.worker import Retry, Worker
from loguru import logger
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError

from src.app.core.config import settings
from src.app.core.db.database import async_session
from src.app.core.worker.db import get_db_session
from src.app.models.seo import Brief, BriefKeyword, Keyword, PageSnapshot, TrackedPage
from src.app.models.serp import (
    BriefCompetitor,
    CompetitorPage,
    CompetitorSnapshot,
    CompetitorSnapshotKeyword,
)
from src.app.services.ai_service import (
    AIService,
    KeywordEmbeddingRequest,
    KeywordExtractionRequest,
    KeywordGenerationRequest,
    KeywordIntentRequest,
)
from src.app.services.semrush_service import (
    SemrushKeywordDataRequest,
    SemrushKeywordRequest,
    SemrushService,
)
from src.app.services.serp_service import SerpApiKeywordRequest
from src.app.core.worker.utils import get_deterministic_job_id, get_job_timeouts, get_tracked_pages

# Constants for retries and timeouts
MAX_RETRIES = 3
RETRY_DELAY = 10  # seconds
HTTP_TIMEOUT = 30.0  # seconds
DB_TRANSACTION_TIMEOUT = 10.0  # seconds
JOB_TIMEOUT = 600  # Match ARQ's default
WAIT_TIMEOUT = JOB_TIMEOUT // 2  # Half the job timeout for waiting on results
queue_name = 'arq:queue'

