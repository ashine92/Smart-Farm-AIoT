"""
Notification Tool - Email and webhook notifications through MCP.
"""

import logging
import os
from typing import Optional

import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def send_notification(
    type: str,
    recipient: str,
    subject: str,
    message: str,
) -> MCPToolResult:
    """Send a notification via email or webhook."""
    if type == "email":
        return await _send_email(recipient, subject, message)
    elif type == "webhook":
        return await _send_webhook(recipient, subject, message)
    else:
        return MCPToolResult.error(f"Unknown notification type: {type}")


async def _send_email(
    recipient: str,
    subject: str,
    message: str,
) -> MCPToolResult:
    """Send email notification."""
    try:
        import aiosmtplib
        from email.mime.text import MIMEText

        smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USERNAME", "")
        smtp_pass = os.getenv("SMTP_PASSWORD", "")
        from_email = os.getenv("SMTP_FROM_EMAIL", "smartfarm@example.com")

        if not smtp_user or not smtp_pass:
            logger.warning("SMTP credentials not configured")
            return MCPToolResult.json_result({
                "status": "skipped",
                "reason": "SMTP not configured",
                "recipient": recipient,
                "subject": subject,
            })

        msg = MIMEText(message)
        msg["Subject"] = subject
        msg["From"] = from_email
        msg["To"] = recipient

        await aiosmtplib.send(
            msg,
            hostname=smtp_host,
            port=smtp_port,
            username=smtp_user,
            password=smtp_pass,
            start_tls=True,
        )

        return MCPToolResult.json_result({
            "status": "sent",
            "type": "email",
            "recipient": recipient,
        })
    except ImportError:
        return MCPToolResult.json_result({
            "status": "skipped",
            "reason": "aiosmtplib not installed",
        })
    except Exception as e:
        return MCPToolResult.error(f"Email failed: {str(e)}")


async def _send_webhook(
    url: str,
    subject: str,
    message: str,
) -> MCPToolResult:
    """Send webhook notification."""
    try:
        webhook_url = url or os.getenv("WEBHOOK_URL", "")
        if not webhook_url:
            return MCPToolResult.json_result({
                "status": "skipped",
                "reason": "No webhook URL",
            })

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                webhook_url,
                json={
                    "text": f"**{subject}**\n{message}",
                    "subject": subject,
                    "message": message,
                },
            )
            response.raise_for_status()

        return MCPToolResult.json_result({
            "status": "sent",
            "type": "webhook",
            "url": webhook_url,
        })
    except Exception as e:
        return MCPToolResult.error(f"Webhook failed: {str(e)}")


def register_notification_tools() -> None:
    """Register notification tools."""
    tool_registry.register(
        name="notification.send",
        description="Send a notification via email or webhook",
        handler=send_notification,
        input_schema=ToolInputSchema(
            properties={
                "type": {"type": "string", "description": "Notification type: email, webhook"},
                "recipient": {"type": "string", "description": "Recipient (email or webhook URL)"},
                "subject": {"type": "string", "description": "Subject line"},
                "message": {"type": "string", "description": "Message body"},
            },
            required=["type", "recipient", "subject", "message"],
        ),
        required_permission="alarm.manage",
        side_effect=True,
        requires_confirmation=True,
    )
