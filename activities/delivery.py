from typing import Dict, Any
from temporalio import activity
from models.data_models import DeliveryResult, DeliveryType
from services.routers.delivery_router import delivery_router


@activity.defn
async def deliver_results(delivery_input: Dict[str, Any]) -> DeliveryResult:
    """
    Deliver analysis results to the specified destination.
    
    Args:
        delivery_input: Dictionary containing config, formatted_data, and workflow_id
        
    Returns:
        DeliveryResult with delivery status and metadata
    """
    try:
        config = delivery_input.get("config", {})
        formatted_data = delivery_input.get("formatted_data", {})
        workflow_id = delivery_input.get("workflow_id", "unknown")
        
        delivery_type = DeliveryType(config.get("type"))
        destination = config.get("destination")
        
        if not delivery_type or not destination:
            return DeliveryResult(
                success=False,
                error="Missing delivery type or destination in config"
            )
        
        if not formatted_data:
            return DeliveryResult(
                success=False,
                error="No formatted data provided for delivery"
            )
        
        activity.logger.info(f"Delivering results via {delivery_type} to {destination}")
        
        # Perform delivery
        delivery_result = await delivery_router.deliver(
            delivery_type=delivery_type,
            destination=destination,
            formatted_data=formatted_data,
            workflow_id=workflow_id
        )
        
        if delivery_result["success"]:
            activity.logger.info(f"Successfully delivered results via {delivery_type} to {destination}")
            
            return DeliveryResult(
                success=True,
                delivery_id=delivery_result.get("delivery_id"),
                delivery_status="delivered",
                metadata={
                    "delivery_type": delivery_type.value,
                    "destination": destination,
                    "workflow_id": workflow_id,
                    **{k: v for k, v in delivery_result.items() if k not in ["success", "delivery_id"]}
                }
            )
        else:
            return DeliveryResult(
                success=False,
                error=delivery_result.get("error", "Delivery failed"),
                delivery_status="failed",
                metadata={
                    "delivery_type": delivery_type.value,
                    "destination": destination,
                    "workflow_id": workflow_id
                }
            )
            
    except Exception as e:
        activity.logger.error(f"Failed to deliver results: {str(e)}")
        return DeliveryResult(
            success=False,
            error=f"Delivery failed: {str(e)}",
            delivery_status="error"
        )