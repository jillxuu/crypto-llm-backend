from datetime import datetime
from sqlalchemy import create_engine, Column, String, DateTime, Text, Float, Integer, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.dialects.postgresql import UUID
import uuid

from .config import settings

Base = declarative_base()


class WorkflowExecutionDB(Base):
    __tablename__ = "workflow_executions"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(String(255), unique=True, nullable=False, index=True)
    ticker = Column(String(10), nullable=False, index=True)
    delivery_config = Column(JSON, nullable=False)
    execution_type = Column(String(50), nullable=False)
    status = Column(String(50), nullable=False, index=True)
    request_metadata = Column(JSON)
    
    # Result data
    questions = Column(JSON)
    answers = Column(JSON)
    summary = Column(Text)
    result_metadata = Column(JSON)
    
    # Error handling
    error_message = Column(Text)
    
    # Timing
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    execution_time_seconds = Column(Float)


class ActivityLogDB(Base):
    __tablename__ = "activity_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workflow_id = Column(String(255), nullable=False, index=True)
    activity_name = Column(String(255), nullable=False)
    status = Column(String(50), nullable=False)
    input_data = Column(JSON)
    output_data = Column(JSON)
    error_message = Column(Text)
    execution_time_seconds = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class CacheEntryDB(Base):
    __tablename__ = "cache_entries"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cache_key = Column(String(500), unique=True, nullable=False, index=True)
    cache_value = Column(JSON, nullable=False)
    ttl_seconds = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


engine = create_engine(settings.postgres_url, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def create_tables():
    Base.metadata.create_all(bind=engine)


def get_db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()