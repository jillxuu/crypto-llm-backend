import asyncio
import aiohttp
import smtplib
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, Optional
from temporalio import activity

from core.config import settings
from models.data_models import DeliveryType


class DeliveryRouter:
    
    async def deliver(self, delivery_type: DeliveryType, destination: str, formatted_data: Dict[str, Any], workflow_id: str) -> Dict[str, Any]:
        """
        Route delivery based on type.
        
        Args:
            delivery_type: Type of delivery (webhook, email, slack)
            destination: Destination address/URL/channel
            formatted_data: Pre-formatted data for all delivery types
            workflow_id: Workflow identifier for tracking
            
        Returns:
            Delivery result with status and metadata
        """
        
        try:
            if delivery_type == DeliveryType.WEBHOOK:
                return await self._deliver_webhook(destination, formatted_data["webhook"], workflow_id)
            elif delivery_type == DeliveryType.EMAIL:
                return await self._deliver_email(destination, formatted_data["email"], workflow_id)
            elif delivery_type == DeliveryType.SLACK:
                return await self._deliver_slack(destination, formatted_data["slack"], workflow_id)
            else:
                raise ValueError(f"Unsupported delivery type: {delivery_type}")
                
        except Exception as e:
            activity.logger.error(f"Delivery failed for {delivery_type} to {destination}: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "delivery_id": None,
                "delivery_status": "failed"
            }
    
    async def _deliver_webhook(self, webhook_url: str, data: Dict[str, Any], workflow_id: str) -> Dict[str, Any]:
        """Deliver results via webhook."""
        
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "CryptoLLM-Backend/1.0",
            "X-Workflow-ID": workflow_id
        }
        
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=settings.webhook_timeout)) as session:
                async with session.post(webhook_url, json=data, headers=headers) as response:
                    response_text = await response.text()
                    
                    if response.status == 200:
                        return {
                            "success": True,
                            "delivery_id": f"webhook_{workflow_id}",
                            "delivery_status": "delivered",
                            "response_status": response.status,
                            "response_data": response_text[:500] if response_text else None
                        }
                    else:
                        raise Exception(f"Webhook returned status {response.status}: {response_text}")
                        
        except asyncio.TimeoutError:
            raise Exception(f"Webhook timeout after {settings.webhook_timeout} seconds")
        except Exception as e:
            raise Exception(f"Webhook delivery failed: {str(e)}")
    
    async def _deliver_email(self, email_address: str, email_data: Dict[str, str], workflow_id: str) -> Dict[str, Any]:
        """Deliver results via email."""
        
        if not settings.smtp_username or not settings.smtp_password:
            raise Exception("SMTP credentials not configured")
        
        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = email_data["subject"]
            msg['From'] = settings.smtp_username
            msg['To'] = email_address
            msg['X-Workflow-ID'] = workflow_id
            
            # Attach plain text and HTML parts
            text_part = MIMEText(email_data["text"], 'plain', 'utf-8')
            html_part = MIMEText(email_data["html"], 'html', 'utf-8')
            
            msg.attach(text_part)
            msg.attach(html_part)
            
            # Send email
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
                server.starttls()
                server.login(settings.smtp_username, settings.smtp_password)
                server.send_message(msg)
            
            return {
                "success": True,
                "delivery_id": f"email_{workflow_id}",
                "delivery_status": "delivered",
                "recipient": email_address,
                "subject": email_data["subject"]
            }
            
        except Exception as e:
            raise Exception(f"Email delivery failed: {str(e)}")
    
    async def _deliver_slack(self, channel_or_webhook: str, slack_data: Dict[str, Any], workflow_id: str) -> Dict[str, Any]:
        """Deliver results via Slack."""
        
        try:
            if channel_or_webhook.startswith("http"):
                # Slack webhook URL
                return await self._deliver_slack_webhook(channel_or_webhook, slack_data, workflow_id)
            else:
                # Slack channel (requires bot token)
                return await self._deliver_slack_api(channel_or_webhook, slack_data, workflow_id)
                
        except Exception as e:
            raise Exception(f"Slack delivery failed: {str(e)}")
    
    async def _deliver_slack_webhook(self, webhook_url: str, data: Dict[str, Any], workflow_id: str) -> Dict[str, Any]:
        """Deliver via Slack incoming webhook."""
        
        headers = {
            "Content-Type": "application/json"
        }
        
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.post(webhook_url, json=data, headers=headers) as response:
                    if response.status == 200:
                        return {
                            "success": True,
                            "delivery_id": f"slack_webhook_{workflow_id}",
                            "delivery_status": "delivered",
                            "response_status": response.status
                        }
                    else:
                        response_text = await response.text()
                        raise Exception(f"Slack webhook returned status {response.status}: {response_text}")
                        
        except Exception as e:
            raise Exception(f"Slack webhook delivery failed: {str(e)}")
    
    async def _deliver_slack_api(self, channel: str, data: Dict[str, Any], workflow_id: str) -> Dict[str, Any]:
        """Deliver via Slack Web API."""
        
        if not settings.slack_bot_token:
            raise Exception("Slack bot token not configured")
        
        headers = {
            "Authorization": f"Bearer {settings.slack_bot_token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "channel": channel,
            "blocks": data.get("blocks", []),
            "text": data.get("text", "Crypto Analysis Report")
        }
        
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
                async with session.post(
                    "https://slack.com/api/chat.postMessage",
                    json=payload,
                    headers=headers
                ) as response:
                    
                    response_data = await response.json()
                    
                    if response_data.get("ok"):
                        return {
                            "success": True,
                            "delivery_id": f"slack_api_{workflow_id}",
                            "delivery_status": "delivered",
                            "channel": channel,
                            "message_ts": response_data.get("ts")
                        }
                    else:
                        error_msg = response_data.get("error", "Unknown Slack API error")
                        raise Exception(f"Slack API error: {error_msg}")
                        
        except Exception as e:
            raise Exception(f"Slack API delivery failed: {str(e)}")


delivery_router = DeliveryRouter()