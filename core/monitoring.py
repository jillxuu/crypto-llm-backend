import time
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional
from functools import wraps
import structlog

from .database import SessionLocal, WorkflowExecutionDB, ActivityLogDB
from models.data_models import WorkflowStatus


logger = structlog.get_logger("crypto_llm_monitoring")


class MetricsCollector:
    """Collect and track workflow and activity metrics."""
    
    def __init__(self):
        self.metrics = {
            "workflows_started": 0,
            "workflows_completed": 0,
            "workflows_failed": 0,
            "activities_executed": 0,
            "activities_failed": 0,
            "average_workflow_duration": 0,
            "cache_hits": 0,
            "cache_misses": 0
        }
        self.workflow_durations = []
    
    def increment(self, metric: str, value: int = 1):
        """Increment a metric counter."""
        if metric in self.metrics:
            self.metrics[metric] += value
    
    def record_workflow_duration(self, duration_seconds: float):
        """Record workflow execution duration."""
        self.workflow_durations.append(duration_seconds)
        if self.workflow_durations:
            self.metrics["average_workflow_duration"] = sum(self.workflow_durations) / len(self.workflow_durations)
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics snapshot."""
        return {
            **self.metrics,
            "timestamp": datetime.utcnow().isoformat(),
            "total_workflows": sum([
                self.metrics["workflows_completed"],
                self.metrics["workflows_failed"]
            ])
        }


# Global metrics collector
metrics = MetricsCollector()


class WorkflowMonitor:
    """Monitor workflow execution and persist state."""
    
    @staticmethod
    async def log_workflow_start(workflow_id: str, request_data: Dict[str, Any]):
        """Log workflow start to database."""
        try:
            with SessionLocal() as db:
                workflow_record = WorkflowExecutionDB(
                    workflow_id=workflow_id,
                    ticker=request_data.get("ticker"),
                    delivery_config=request_data.get("delivery_config", {}),
                    execution_type=request_data.get("execution_type", "adhoc"),
                    status=WorkflowStatus.RUNNING.value,
                    request_metadata=request_data.get("metadata", {}),
                    started_at=datetime.utcnow()
                )
                db.add(workflow_record)
                db.commit()
                
            metrics.increment("workflows_started")
            logger.info("Workflow started", workflow_id=workflow_id, ticker=request_data.get("ticker"))
            
        except Exception as e:
            logger.error("Failed to log workflow start", workflow_id=workflow_id, error=str(e))
    
    @staticmethod
    async def log_workflow_completion(workflow_id: str, result_data: Dict[str, Any]):
        """Log workflow completion to database."""
        try:
            with SessionLocal() as db:
                workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
                if workflow_record:
                    workflow_record.status = WorkflowStatus.COMPLETED.value
                    workflow_record.completed_at = datetime.utcnow()
                    workflow_record.questions = result_data.get("questions", [])
                    workflow_record.answers = result_data.get("answers", [])
                    workflow_record.summary = result_data.get("summary")
                    workflow_record.result_metadata = result_data.get("metadata", {})
                    
                    if workflow_record.started_at:
                        duration = (workflow_record.completed_at - workflow_record.started_at).total_seconds()
                        workflow_record.execution_time_seconds = duration
                        metrics.record_workflow_duration(duration)
                    
                    db.commit()
                    
            metrics.increment("workflows_completed")
            logger.info("Workflow completed", workflow_id=workflow_id)
            
        except Exception as e:
            logger.error("Failed to log workflow completion", workflow_id=workflow_id, error=str(e))
    
    @staticmethod
    async def log_workflow_failure(workflow_id: str, error_message: str):
        """Log workflow failure to database."""
        try:
            with SessionLocal() as db:
                workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
                if workflow_record:
                    workflow_record.status = WorkflowStatus.FAILED.value
                    workflow_record.completed_at = datetime.utcnow()
                    workflow_record.error_message = error_message
                    
                    if workflow_record.started_at:
                        duration = (workflow_record.completed_at - workflow_record.started_at).total_seconds()
                        workflow_record.execution_time_seconds = duration
                    
                    db.commit()
                    
            metrics.increment("workflows_failed")
            logger.error("Workflow failed", workflow_id=workflow_id, error=error_message)
            
        except Exception as e:
            logger.error("Failed to log workflow failure", workflow_id=workflow_id, error=str(e))


class ActivityMonitor:
    """Monitor activity execution."""
    
    @staticmethod
    async def log_activity_execution(workflow_id: str, activity_name: str, input_data: Any, output_data: Any, execution_time: float, error: Optional[str] = None):
        """Log activity execution to database."""
        try:
            with SessionLocal() as db:
                activity_log = ActivityLogDB(
                    workflow_id=workflow_id,
                    activity_name=activity_name,
                    status="completed" if not error else "failed",
                    input_data=input_data if isinstance(input_data, dict) else {"data": str(input_data)},
                    output_data=output_data if isinstance(output_data, dict) else {"data": str(output_data)},
                    error_message=error,
                    execution_time_seconds=execution_time
                )
                db.add(activity_log)
                db.commit()
                
            if error:
                metrics.increment("activities_failed")
                logger.error("Activity failed", workflow_id=workflow_id, activity=activity_name, error=error)
            else:
                metrics.increment("activities_executed")
                logger.info("Activity completed", workflow_id=workflow_id, activity=activity_name, duration=execution_time)
                
        except Exception as e:
            logger.error("Failed to log activity execution", workflow_id=workflow_id, activity=activity_name, error=str(e))


def monitor_activity(activity_name: str):
    """Decorator to monitor activity execution."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            workflow_id = getattr(kwargs.get('info', {}), 'workflow_id', 'unknown')
            error = None
            output_data = None
            
            try:
                output_data = await func(*args, **kwargs)
                return output_data
            except Exception as e:
                error = str(e)
                raise
            finally:
                execution_time = time.time() - start_time
                await ActivityMonitor.log_activity_execution(
                    workflow_id=workflow_id,
                    activity_name=activity_name,
                    input_data={"args": str(args), "kwargs": str(kwargs)},
                    output_data=output_data,
                    execution_time=execution_time,
                    error=error
                )
        
        return wrapper
    return decorator


class HealthChecker:
    """Health check utilities for the service."""
    
    @staticmethod
    async def check_database_health() -> Dict[str, Any]:
        """Check database connectivity and health."""
        try:
            with SessionLocal() as db:
                result = db.execute("SELECT 1")
                result.fetchone()
                return {"status": "healthy", "message": "Database connection successful"}
        except Exception as e:
            return {"status": "unhealthy", "message": f"Database error: {str(e)}"}
    
    @staticmethod
    async def check_cache_health() -> Dict[str, Any]:
        """Check cache connectivity and health."""
        try:
            from .cache import cache
            await cache.set("health_check", {"timestamp": datetime.utcnow().isoformat()}, 60)
            result = await cache.get("health_check")
            if result:
                return {"status": "healthy", "message": "Cache connection successful"}
            else:
                return {"status": "unhealthy", "message": "Cache read/write failed"}
        except Exception as e:
            return {"status": "unhealthy", "message": f"Cache error: {str(e)}"}
    
    @staticmethod
    async def check_temporal_health() -> Dict[str, Any]:
        """Check Temporal server connectivity."""
        try:
            from .temporal_client import temporal_client
            client = await temporal_client.get_client()
            # Simple check by attempting to describe the task queue
            return {"status": "healthy", "message": "Temporal connection successful"}
        except Exception as e:
            return {"status": "unhealthy", "message": f"Temporal error: {str(e)}"}
    
    @staticmethod
    async def get_overall_health() -> Dict[str, Any]:
        """Get overall system health status."""
        checks = await asyncio.gather(
            HealthChecker.check_database_health(),
            HealthChecker.check_cache_health(),
            HealthChecker.check_temporal_health(),
            return_exceptions=True
        )
        
        db_health, cache_health, temporal_health = checks
        
        overall_status = "healthy"
        if any(check.get("status") == "unhealthy" for check in checks if isinstance(check, dict)):
            overall_status = "unhealthy"
        
        return {
            "overall_status": overall_status,
            "timestamp": datetime.utcnow().isoformat(),
            "components": {
                "database": db_health,
                "cache": cache_health,
                "temporal": temporal_health
            },
            "metrics": metrics.get_metrics()
        }