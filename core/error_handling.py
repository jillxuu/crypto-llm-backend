import asyncio
from typing import Any, Callable, Optional, Dict
from functools import wraps
import structlog
from temporalio import activity
from temporalio.exceptions import ActivityError, ApplicationError

logger = structlog.get_logger("crypto_llm_errors")


class CryptoLLMError(Exception):
    """Base exception for crypto LLM backend."""
    def __init__(self, message: str, error_code: str = None, details: Dict[str, Any] = None):
        super().__init__(message)
        self.message = message
        self.error_code = error_code or "GENERAL_ERROR"
        self.details = details or {}


class ValidationError(CryptoLLMError):
    """Raised when input validation fails."""
    def __init__(self, message: str, details: Dict[str, Any] = None):
        super().__init__(message, "VALIDATION_ERROR", details)


class ExternalServiceError(CryptoLLMError):
    """Raised when external service call fails."""
    def __init__(self, service: str, message: str, details: Dict[str, Any] = None):
        super().__init__(f"{service} error: {message}", f"{service.upper()}_ERROR", details)
        self.service = service


class RateLimitError(CryptoLLMError):
    """Raised when rate limit is exceeded."""
    def __init__(self, service: str, details: Dict[str, Any] = None):
        super().__init__(f"Rate limit exceeded for {service}", "RATE_LIMIT_ERROR", details)
        self.service = service


class DeliveryError(CryptoLLMError):
    """Raised when delivery fails."""
    def __init__(self, delivery_type: str, message: str, details: Dict[str, Any] = None):
        super().__init__(f"Delivery failed ({delivery_type}): {message}", "DELIVERY_ERROR", details)
        self.delivery_type = delivery_type


class RetryableError(CryptoLLMError):
    """Raised for errors that should be retried."""
    def __init__(self, message: str, retry_after: Optional[int] = None, details: Dict[str, Any] = None):
        super().__init__(message, "RETRYABLE_ERROR", details)
        self.retry_after = retry_after


def handle_activity_errors(activity_name: str):
    """Decorator to handle and log activity errors consistently."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            
            except ValidationError as e:
                logger.error("Validation error in activity", 
                           activity=activity_name, 
                           error=e.message, 
                           details=e.details)
                # Don't retry validation errors
                raise ApplicationError(f"Validation failed: {e.message}", non_retryable=True)
            
            except RateLimitError as e:
                logger.warning("Rate limit exceeded", 
                             activity=activity_name, 
                             service=e.service, 
                             details=e.details)
                # Retry after delay for rate limits
                raise ActivityError(f"Rate limit exceeded: {e.message}")
            
            except ExternalServiceError as e:
                logger.error("External service error", 
                           activity=activity_name, 
                           service=e.service, 
                           error=e.message, 
                           details=e.details)
                # Retry external service errors
                raise ActivityError(f"External service error: {e.message}")
            
            except DeliveryError as e:
                logger.error("Delivery error", 
                           activity=activity_name, 
                           delivery_type=e.delivery_type, 
                           error=e.message, 
                           details=e.details)
                # Don't fail the entire workflow for delivery errors in most cases
                # Let the activity decide based on delivery criticality
                raise ActivityError(f"Delivery error: {e.message}")
            
            except RetryableError as e:
                logger.warning("Retryable error", 
                             activity=activity_name, 
                             error=e.message, 
                             retry_after=e.retry_after, 
                             details=e.details)
                # Retry with backoff
                raise ActivityError(f"Retryable error: {e.message}")
            
            except asyncio.TimeoutError as e:
                logger.error("Timeout in activity", 
                           activity=activity_name, 
                           error=str(e))
                # Retry timeouts
                raise ActivityError(f"Activity timeout: {str(e)}")
            
            except Exception as e:
                logger.error("Unexpected error in activity", 
                           activity=activity_name, 
                           error=str(e), 
                           error_type=type(e).__name__)
                # Generic retry for unexpected errors
                raise ActivityError(f"Unexpected error: {str(e)}")
                
        return wrapper
    return decorator


class CircuitBreaker:
    """Circuit breaker pattern for external service calls."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    
    async def call(self, func: Callable, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        
        if self.state == "OPEN":
            if self._should_attempt_reset():
                self.state = "HALF_OPEN"
            else:
                raise ExternalServiceError(
                    "circuit_breaker",
                    f"Circuit breaker is OPEN. Too many failures ({self.failure_count})"
                )
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
            
        except Exception as e:
            self._on_failure()
            raise
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self.last_failure_time is None:
            return True
        
        import time
        return (time.time() - self.last_failure_time) >= self.recovery_timeout
    
    def _on_success(self):
        """Reset circuit breaker on successful call."""
        self.failure_count = 0
        self.state = "CLOSED"
        self.last_failure_time = None
    
    def _on_failure(self):
        """Update circuit breaker state on failed call."""
        import time
        self.failure_count += 1
        self.last_failure_time = time.time()
        
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"


# Global circuit breakers for external services
openai_circuit_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=30)
perplexity_circuit_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=30)


async def with_circuit_breaker(service: str, func: Callable, *args, **kwargs):
    """Execute function with appropriate circuit breaker."""
    circuit_breaker = None
    
    if service.lower() == "openai":
        circuit_breaker = openai_circuit_breaker
    elif service.lower() == "perplexity":
        circuit_breaker = perplexity_circuit_breaker
    
    if circuit_breaker:
        return await circuit_breaker.call(func, *args, **kwargs)
    else:
        return await func(*args, **kwargs)


def safe_json_serialize(obj: Any) -> Dict[str, Any]:
    """Safely serialize objects to JSON-compatible format."""
    try:
        import json
        from datetime import datetime
        
        def serialize_value(value):
            if isinstance(value, datetime):
                return value.isoformat()
            elif hasattr(value, '__dict__'):
                return {k: serialize_value(v) for k, v in value.__dict__.items()}
            elif isinstance(value, (list, tuple)):
                return [serialize_value(item) for item in value]
            elif isinstance(value, dict):
                return {k: serialize_value(v) for k, v in value.items()}
            else:
                try:
                    json.dumps(value)
                    return value
                except (TypeError, ValueError):
                    return str(value)
        
        return serialize_value(obj)
        
    except Exception as e:
        logger.warning("Failed to serialize object", error=str(e))
        return {"serialization_error": str(e), "object_type": type(obj).__name__}


class ErrorReporter:
    """Centralized error reporting and alerting."""
    
    @staticmethod
    async def report_critical_error(error: Exception, context: Dict[str, Any] = None):
        """Report critical errors that need immediate attention."""
        error_data = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context": context or {},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.critical("Critical error reported", **safe_json_serialize(error_data))
        
        # Here you could integrate with external alerting systems like:
        # - Slack notifications
        # - Email alerts
        # - PagerDuty
        # - Custom webhook notifications
    
    @staticmethod
    async def report_workflow_failure(workflow_id: str, error: Exception, context: Dict[str, Any] = None):
        """Report workflow failures with context."""
        error_data = {
            "workflow_id": workflow_id,
            "error_type": type(error).__name__,
            "error_message": str(error),
            "context": context or {},
            "timestamp": datetime.utcnow().isoformat()
        }
        
        logger.error("Workflow failure reported", **safe_json_serialize(error_data))
        
        # Could trigger workflow-specific alerts or recovery procedures