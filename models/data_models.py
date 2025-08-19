from datetime import datetime
from typing import List, Optional, Dict, Any
from enum import Enum
from pydantic import BaseModel, Field
from dataclasses import dataclass


class DeliveryType(str, Enum):
    WEBHOOK = "webhook"
    EMAIL = "email"
    SLACK = "slack"


class ExecutionType(str, Enum):
    ADHOC = "adhoc"
    PERIODIC = "periodic"


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DeliveryConfig(BaseModel):
    type: DeliveryType
    destination: str
    format: str = "json"
    headers: Optional[Dict[str, str]] = None


class WorkflowRequest(BaseModel):
    ticker: str = Field(..., regex="^(BTC|ETH|APT)$")
    delivery_config: DeliveryConfig
    execution_type: ExecutionType = ExecutionType.ADHOC
    workflow_id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class QuestionAnswer(BaseModel):
    question: str
    answer: str
    sources: Optional[List[str]] = None


class LLMResult(BaseModel):
    ticker: str
    questions: List[str]
    answers: List[QuestionAnswer]
    summary: str
    timestamp: datetime
    workflow_id: str
    execution_time_seconds: float
    metadata: Optional[Dict[str, Any]] = None


class WorkflowExecution(BaseModel):
    workflow_id: str
    request: WorkflowRequest
    status: WorkflowStatus
    result: Optional[LLMResult] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    execution_time_seconds: Optional[float] = None


@dataclass
class ActivityResult:
    success: bool
    data: Any = None
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class ValidationResult(ActivityResult):
    ticker: Optional[str] = None


@dataclass
class QuestionGenerationResult(ActivityResult):
    questions: Optional[List[str]] = None
    

@dataclass  
class SearchResult(ActivityResult):
    answers: Optional[List[QuestionAnswer]] = None


@dataclass
class FormattingResult(ActivityResult):
    formatted_data: Optional[Dict[str, Any]] = None
    summary: Optional[str] = None


@dataclass
class DeliveryResult(ActivityResult):
    delivery_id: Optional[str] = None
    delivery_status: Optional[str] = None