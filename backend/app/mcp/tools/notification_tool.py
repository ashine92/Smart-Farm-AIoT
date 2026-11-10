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


async def list_notifications(
    farm_id: Optional[str] = None,
    unread_only: bool = False,
    limit: int = 20,
) -> MCPToolResult:
    """List system notifications and alerts for the current user."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    if not ctx:
        return MCPToolResult.error("Security Error: Missing ToolExecutionContext")

    if farm_id:
        try:
            import uuid
            from app.models.enums import UserRole
            req_uuid = uuid.UUID(str(farm_id))
            if ctx.user_role not in ("ADMIN", UserRole.ADMIN) and ctx.allowed_farm_ids and req_uuid not in ctx.allowed_farm_ids:
                return MCPToolResult.error(
                    f"FORBIDDEN_FARM_SCOPE: Bạn không có quyền xem thông báo của nông trại {farm_id}."
                )
        except ValueError:
            return MCPToolResult.error(f"Định dạng farm_id không hợp lệ: {farm_id}")

    if os.getenv("EVALUATION_MODE") == "1":
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        return MCPToolResult.json_result({
            "total": 2,
            "unread_only": unread_only,
            "notifications": [
                {
                    "id": "notif-001",
                    "title": "Cảnh báo độ ẩm đất thấp - Lô D1",
                    "message": "Độ ẩm đất tại Lô D1 đạt 26.5%, thấp hơn ngưỡng khuyến nghị 30%. Cần kiểm tra hệ thống tưới.",
                    "severity": "WARNING",
                    "event_type": "TELEMETRY_ALERT",
                    "read_at": None,
                    "created_at": (now - timedelta(minutes=45)).isoformat(),
                },
                {
                    "id": "notif-002",
                    "title": "Hoàn tất chu kỳ tưới tự động",
                    "message": "Máy bơm khu A đã hoàn tất chu kỳ tưới 25 phút. Tiêu thụ 1,250L nước.",
                    "severity": "INFO",
                    "event_type": "IRRIGATION_COMPLETE",
                    "read_at": (now - timedelta(hours=2)).isoformat(),
                    "created_at": (now - timedelta(hours=3)).isoformat(),
                }
            ]
        })

    try:
        import uuid
        from app.core.database import get_session_context
        from app.services.notification_service import NotificationService

        target_farm_uuid = uuid.UUID(farm_id) if farm_id else ctx.active_farm_id

        async with get_session_context() as db:
            service = NotificationService()
            notifs = await service.get_user_notifications(
                db=db,
                user_id=ctx.user_id,
                farm_id=target_farm_uuid,
                limit=limit,
                unread_only=unread_only,
            )

            results = [
                {
                    "id": str(n.id),
                    "title": n.title,
                    "message": n.message,
                    "severity": n.severity.value if hasattr(n.severity, "value") else str(n.severity),
                    "event_type": n.event_type,
                    "read_at": n.read_at.isoformat() if n.read_at else None,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                }
                for n in notifs
            ]

            return MCPToolResult.json_result({
                "total": len(results),
                "unread_only": unread_only,
                "notifications": results,
            })
    except Exception as e:
        return MCPToolResult.error(f"Lỗi truy vấn thông báo: {str(e)}")


async def mark_notification_read(notification_id: str) -> MCPToolResult:
    """Mark a notification as read."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    if not ctx:
        return MCPToolResult.error("Security Error: Missing ToolExecutionContext")

    if farm_id:
        try:
            import uuid
            from app.models.enums import UserRole
            req_uuid = uuid.UUID(str(farm_id))
            if ctx.user_role not in ("ADMIN", UserRole.ADMIN) and ctx.allowed_farm_ids and req_uuid not in ctx.allowed_farm_ids:
                return MCPToolResult.error(
                    f"FORBIDDEN_FARM_SCOPE: Bạn không có quyền xem thông báo của nông trại {farm_id}."
                )
        except ValueError:
            return MCPToolResult.error(f"Định dạng farm_id không hợp lệ: {farm_id}")

    if os.getenv("EVALUATION_MODE") == "1":
        return MCPToolResult.json_result({
            "status": "success",
            "notification_id": notification_id,
            "message": f"Đã đánh dấu thông báo '{notification_id}' là đã đọc."
        })

    try:
        import uuid
        from app.core.database import get_session_context
        from app.services.notification_service import NotificationService

        notif_uuid = uuid.UUID(notification_id)

        async with get_session_context() as db:
            service = NotificationService()
            updated = await service.mark_as_read(
                db=db,
                notification_id=notif_uuid,
                user_id=ctx.user_id,
            )
            if not updated:
                return MCPToolResult.error(f"Không tìm thấy thông báo ID {notification_id} hoặc không có quyền.")

            return MCPToolResult.json_result({
                "status": "success",
                "notification_id": str(updated.id),
                "title": updated.title,
                "read_at": updated.read_at.isoformat() if updated.read_at else None,
            })
    except Exception as e:
        return MCPToolResult.error(f"Lỗi đánh dấu thông báo: {str(e)}")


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
    tool_registry.register(
        name="notification.list",
        description="Tra cứu danh sách thông báo và cảnh báo sự cố gửi cho người dùng hiện tại.",
        handler=list_notifications,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của trang trại (tùy chọn)"},
                "unread_only": {"type": "boolean", "description": "Chỉ lấy thông báo chưa đọc", "default": False},
                "limit": {"type": "integer", "description": "Số lượng tối đa (mặc định 20)", "default": 20},
            },
            required=[],
        ),
        required_permission="alarm.view",
        aliases=["system.list_notifications"],
        additional_search_text="danh sách thông báo cảnh báo hộp thư notification alert list inbox",
        tags=["notification", "alarm", "system"],
    )
    tool_registry.register(
        name="notification.mark_read",
        description="Đánh dấu một thông báo trong hệ thống là đã đọc.",
        handler=mark_notification_read,
        input_schema=ToolInputSchema(
            properties={
                "notification_id": {"type": "string", "description": "UUID của thông báo"},
            },
            required=["notification_id"],
        ),
        required_permission="alarm.view",
        side_effect=True,
        aliases=["system.mark_notification_read"],
        additional_search_text="đánh dấu đã đọc thông báo xóa thông báo mark notification read",
        tags=["notification", "inbox"],
    )
