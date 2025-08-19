import asyncio
import uuid
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import structlog

from core.temporal_client import temporal_client
from core.monitoring import HealthChecker, metrics
from core.database import SessionLocal, WorkflowExecutionDB
from models.data_models import WorkflowRequest, WorkflowExecution, WorkflowStatus, DeliveryType, ExecutionType
from workflows.llm_workflow import CryptoNewsAnalysisWorkflow


logger = structlog.get_logger("crypto_llm_api")

app = FastAPI(
    title="Crypto LLM Backend API",
    description="API Gateway integration for crypto news analysis workflows",
    version="1.0.0"
)


class WorkflowStartRequest(BaseModel):
    ticker: str
    delivery_type: DeliveryType
    delivery_destination: str
    execution_type: ExecutionType = ExecutionType.ADHOC
    metadata: Optional[Dict[str, Any]] = None


class WorkflowResponse(BaseModel):
    workflow_id: str
    status: str
    message: str


class WorkflowStatusResponse(BaseModel):
    workflow_id: str
    status: WorkflowStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    execution_time_seconds: Optional[float] = None
    ticker: Optional[str] = None
    error_message: Optional[str] = None
    result_summary: Optional[str] = None


def get_db():
    """Database dependency."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
async def health_check():
    """Comprehensive health check endpoint."""
    health_status = await HealthChecker.get_overall_health()
    
    status_code = 200 if health_status["overall_status"] == "healthy" else 503
    return JSONResponse(content=health_status, status_code=status_code)


@app.get("/metrics")
async def get_metrics():
    """Get system metrics."""
    return metrics.get_metrics()


@app.post("/workflows/start", response_model=WorkflowResponse)
async def start_workflow(
    request: WorkflowStartRequest,
    background_tasks: BackgroundTasks,
    db=Depends(get_db)
):
    """Start a new crypto news analysis workflow."""
    
    try:
        # Generate workflow ID
        workflow_id = f"crypto-analysis-{uuid.uuid4().hex[:12]}"
        
        # Create workflow request
        workflow_request = WorkflowRequest(
            ticker=request.ticker,
            delivery_config={
                "type": request.delivery_type,
                "destination": request.delivery_destination,
                "format": "json"
            },
            execution_type=request.execution_type,
            workflow_id=workflow_id,
            metadata=request.metadata
        )
        
        # Log workflow start to database
        workflow_record = WorkflowExecutionDB(
            workflow_id=workflow_id,
            ticker=request.ticker,
            delivery_config=workflow_request.delivery_config,
            execution_type=request.execution_type.value,
            status=WorkflowStatus.PENDING.value,
            request_metadata=request.metadata or {}
        )
        db.add(workflow_record)
        db.commit()
        
        # Start workflow asynchronously
        background_tasks.add_task(
            execute_workflow_async,
            workflow_id,
            workflow_request
        )
        
        logger.info("Workflow started", workflow_id=workflow_id, ticker=request.ticker)
        
        return WorkflowResponse(
            workflow_id=workflow_id,
            status="started",
            message=f"Crypto news analysis workflow started for {request.ticker}"
        )
        
    except Exception as e:
        logger.error("Failed to start workflow", error=str(e), ticker=request.ticker)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to start workflow: {str(e)}"
        )


async def execute_workflow_async(workflow_id: str, workflow_request: WorkflowRequest):
    """Execute workflow asynchronously in the background."""
    try:
        # Update status to running
        with SessionLocal() as db:
            workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
            if workflow_record:
                workflow_record.status = WorkflowStatus.RUNNING.value
                workflow_record.started_at = datetime.utcnow()
                db.commit()
        
        # Start the temporal workflow
        handle = await temporal_client.start_workflow(
            CryptoNewsAnalysisWorkflow,
            workflow_id,
            workflow_request
        )
        
        # Wait for completion
        result = await handle.result()
        
        # Update database with completion
        with SessionLocal() as db:
            workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
            if workflow_record:
                workflow_record.status = WorkflowStatus.COMPLETED.value
                workflow_record.completed_at = datetime.utcnow()
                workflow_record.questions = result.questions
                workflow_record.answers = [qa.dict() for qa in result.answers]
                workflow_record.summary = result.summary
                workflow_record.result_metadata = result.metadata or {}
                
                if workflow_record.started_at:
                    duration = (workflow_record.completed_at - workflow_record.started_at).total_seconds()
                    workflow_record.execution_time_seconds = duration
                
                db.commit()
        
        logger.info("Workflow completed successfully", workflow_id=workflow_id)
        
    except Exception as e:
        # Update database with failure
        with SessionLocal() as db:
            workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
            if workflow_record:
                workflow_record.status = WorkflowStatus.FAILED.value
                workflow_record.completed_at = datetime.utcnow()
                workflow_record.error_message = str(e)
                
                if workflow_record.started_at:
                    duration = (workflow_record.completed_at - workflow_record.started_at).total_seconds()
                    workflow_record.execution_time_seconds = duration
                
                db.commit()
        
        logger.error("Workflow failed", workflow_id=workflow_id, error=str(e))


@app.get("/workflows/{workflow_id}/status", response_model=WorkflowStatusResponse)
async def get_workflow_status(workflow_id: str, db=Depends(get_db)):
    """Get status of a specific workflow."""
    
    workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
    
    if not workflow_record:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow {workflow_id} not found"
        )
    
    return WorkflowStatusResponse(
        workflow_id=workflow_record.workflow_id,
        status=WorkflowStatus(workflow_record.status),
        created_at=workflow_record.created_at,
        started_at=workflow_record.started_at,
        completed_at=workflow_record.completed_at,
        execution_time_seconds=workflow_record.execution_time_seconds,
        ticker=workflow_record.ticker,
        error_message=workflow_record.error_message,
        result_summary=workflow_record.summary
    )


@app.get("/workflows/{workflow_id}/result")
async def get_workflow_result(workflow_id: str, db=Depends(get_db)):
    """Get detailed result of a completed workflow."""
    
    workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
    
    if not workflow_record:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow {workflow_id} not found"
        )
    
    if workflow_record.status != WorkflowStatus.COMPLETED.value:
        raise HTTPException(
            status_code=400,
            detail=f"Workflow {workflow_id} is not completed. Status: {workflow_record.status}"
        )
    
    return {
        "workflow_id": workflow_record.workflow_id,
        "ticker": workflow_record.ticker,
        "status": workflow_record.status,
        "execution_time_seconds": workflow_record.execution_time_seconds,
        "questions": workflow_record.questions,
        "answers": workflow_record.answers,
        "summary": workflow_record.summary,
        "metadata": workflow_record.result_metadata,
        "completed_at": workflow_record.completed_at.isoformat() if workflow_record.completed_at else None
    }


@app.get("/workflows")
async def list_workflows(
    ticker: Optional[str] = None,
    status: Optional[WorkflowStatus] = None,
    limit: int = 50,
    offset: int = 0,
    db=Depends(get_db)
):
    """List workflows with optional filtering."""
    
    query = db.query(WorkflowExecutionDB)
    
    if ticker:
        query = query.filter(WorkflowExecutionDB.ticker == ticker.upper())
    
    if status:
        query = query.filter(WorkflowExecutionDB.status == status.value)
    
    workflows = query.order_by(
        WorkflowExecutionDB.created_at.desc()
    ).offset(offset).limit(limit).all()
    
    return {
        "workflows": [
            {
                "workflow_id": w.workflow_id,
                "ticker": w.ticker,
                "status": w.status,
                "created_at": w.created_at.isoformat() if w.created_at else None,
                "completed_at": w.completed_at.isoformat() if w.completed_at else None,
                "execution_time_seconds": w.execution_time_seconds,
                "error_message": w.error_message
            }
            for w in workflows
        ],
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": query.count()
        }
    }


@app.post("/workflows/{workflow_id}/cancel")
async def cancel_workflow(workflow_id: str, db=Depends(get_db)):
    """Cancel a running workflow."""
    
    workflow_record = db.query(WorkflowExecutionDB).filter_by(workflow_id=workflow_id).first()
    
    if not workflow_record:
        raise HTTPException(
            status_code=404,
            detail=f"Workflow {workflow_id} not found"
        )
    
    if workflow_record.status not in [WorkflowStatus.PENDING.value, WorkflowStatus.RUNNING.value]:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel workflow in status: {workflow_record.status}"
        )
    
    try:
        # Get workflow handle and cancel
        handle = await temporal_client.get_workflow_handle(workflow_id)
        await handle.cancel()
        
        # Update database
        workflow_record.status = WorkflowStatus.CANCELLED.value
        workflow_record.completed_at = datetime.utcnow()
        db.commit()
        
        logger.info("Workflow cancelled", workflow_id=workflow_id)
        
        return {"workflow_id": workflow_id, "status": "cancelled", "message": "Workflow cancelled successfully"}
        
    except Exception as e:
        logger.error("Failed to cancel workflow", workflow_id=workflow_id, error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to cancel workflow: {str(e)}"
        )


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup."""
    logger.info("Starting Crypto LLM Backend API service")
    
    # Initialize database tables
    from core.database import create_tables
    create_tables()
    
    logger.info("API service started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Shutting down API service")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)