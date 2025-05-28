# src/app/core/logging.py
import logging
import os
from typing import Union

from loguru import logger


class InterceptHandler(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            # Try to resolve level using loguru, fallback to numeric level
            level: Union[str, int] = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        logger.opt(depth=6, exception=record.exc_info).log(level, record.getMessage())


def setup_logging() -> None:
    # Set the log level based on the environment variable
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    # Clear existing handlers from the root logger
    logging.root.handlers = []
    logging.basicConfig(handlers=[InterceptHandler()], level=log_level)

    # Intercept uvicorn loggers
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger_obj = logging.getLogger(name)
        logger_obj.handlers = [InterceptHandler()]
        logger_obj.propagate = False
