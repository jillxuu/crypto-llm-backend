import logging
import structlog
from datetime import datetime
from typing import Any, Dict, Optional

from .config import settings


def configure_logging():
    """Configure structured logging for the application."""
    
    # Configure structlog
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.JSONRenderer()
        ],
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Configure standard logging
    logging.basicConfig(
        format="%(message)s",
        level=getattr(logging, settings.log_level.upper()),
    )


class WorkflowLogger:
    """Structured logger for workflow operations."""
    
    def __init__(self, workflow_id: str):
        self.workflow_id = workflow_id
        self.logger = structlog.get_logger("crypto_llm_workflow")
    
    def info(self, message: str, **kwargs):
        self.logger.info(message, workflow_id=self.workflow_id, **kwargs)
    
    def error(self, message: str, **kwargs):
        self.logger.error(message, workflow_id=self.workflow_id, **kwargs)
    
    def warning(self, message: str, **kwargs):
        self.logger.warning(message, workflow_id=self.workflow_id, **kwargs)
    
    def debug(self, message: str, **kwargs):
        self.logger.debug(message, workflow_id=self.workflow_id, **kwargs)


class ActivityLogger:
    """Structured logger for activity operations."""
    
    def __init__(self, activity_name: str, workflow_id: Optional[str] = None):
        self.activity_name = activity_name
        self.workflow_id = workflow_id
        self.logger = structlog.get_logger("crypto_llm_activity")
    
    def info(self, message: str, **kwargs):
        self.logger.info(
            message, 
            activity=self.activity_name, 
            workflow_id=self.workflow_id,
            **kwargs
        )
    
    def error(self, message: str, **kwargs):
        self.logger.error(
            message, 
            activity=self.activity_name, 
            workflow_id=self.workflow_id,
            **kwargs
        )
    
    def warning(self, message: str, **kwargs):
        self.logger.warning(
            message, 
            activity=self.activity_name, 
            workflow_id=self.workflow_id,
            **kwargs
        )
    
    def debug(self, message: str, **kwargs):
        self.logger.debug(
            message, 
            activity=self.activity_name, 
            workflow_id=self.workflow_id,
            **kwargs
        )


# Initialize logging on module import
configure_logging()