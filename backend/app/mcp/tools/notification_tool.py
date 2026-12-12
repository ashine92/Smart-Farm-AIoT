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
    from app.services.email_test_guard import reserve_email, finish_email, EmailTestBlocked
    try:
        receipt = reserve_email(recipient, subject, message)
    except EmailTestBlocked as exc:
        return MCPToolResult.error(str(exc))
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
        finish_email(receipt, "smtp_accepted")
        from app.citations.provenance import record_source
        record_source('email_transport','Biên nhận SMTP',provider=smtp_host,state='accepted',
            scope={'channel':'email','recipient_scope':'resolved_by_backend'},limitations=['Máy chủ SMTP đã tiếp nhận; chưa có bằng chứng thư đã được giao.'])

        return MCPToolResult.json_result({
            "status": "smtp_accepted",
            "type": "email",
            "recipient": recipient,
        })
    except ImportError:
        finish_email(receipt, "failed")
        return MCPToolResult.json_result({
            "status": "skipped",
            "reason": "aiosmtplib not installed",
        })
    except Exception as e:
        finish_email(receipt, "failed")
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

        from app.citations.provenance import record_source
        from urllib.parse import urlsplit
        record_source('webhook_transport','Biên nhận webhook',provider=urlsplit(webhook_url).hostname,state='accepted',
            limitations=['Chỉ xác nhận HTTP đã tiếp nhận; không phải xác nhận người nhận đã đọc.'])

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
            if ctx.user_role not in ("ADMIN", UserRole.ADMIN) and req_uuid not in (ctx.allowed_farm_ids or set()):
                return MCPToolResult.error(
                    f"FORBIDDEN_FARM_SCOPE: Bạn không có quyền xem thông báo của nông trại {farm_id}."
                )
        except ValueError:
            return MCPToolResult.error(f"Định dạng farm_id không hợp lệ: {farm_id}")

    try:
        import uuid
        from app.core.database import get_session_context
        from app.services.notification_service import NotificationService

        target_farm_uuid = uuid.UUID(farm_id) if farm_id else ctx.active_farm_id
        if not target_farm_uuid:return MCPToolResult.json_result({'status':'clarification_required','message':'Cần chọn trang trại để đọc thông báo đúng phạm vi.'})
        if str(getattr(ctx.user_role,'value',ctx.user_role)).upper()!='ADMIN' and target_farm_uuid not in (ctx.allowed_farm_ids or set()):return MCPToolResult.error('FORBIDDEN_FARM_SCOPE: Bạn không có quyền với trang trại đã chọn.')
        if not isinstance(limit,int) or isinstance(limit,bool) or not 1<=limit<=100:return MCPToolResult.error('INVALID_LIMIT: Số thông báo phải từ 1 đến 100.')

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
                "returned_count": len(results),
                "farm_id":str(target_farm_uuid) if target_farm_uuid else None,
                "unread_only": unread_only,
                "notifications": results,
            })
    except Exception as e:
        return MCPToolResult.error(f"Lỗi truy vấn thông báo: {str(e)}")


async def mark_notification_read(notification_id: Optional[str] = None) -> MCPToolResult:
    """Mark a notification as read."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    if not ctx:
        return MCPToolResult.error("Security Error: Missing ToolExecutionContext")

    if not notification_id:
        return MCPToolResult.json_result({'status':'clarification_required','message':'Bạn muốn đánh dấu thông báo nào? Hãy chọn ID từ danh sách thật; không tự đánh dấu tất cả.'})
    import uuid
    try: notif_uuid=uuid.UUID(notification_id)
    except (ValueError,TypeError):return MCPToolResult.error('INVALID_ENTITY_ID: ID thông báo không hợp lệ. Hãy chọn từ danh sách thật.')
    if not ctx.active_farm_id:return MCPToolResult.json_result({'status':'clarification_required','message':'Cần chọn trang trại trước khi đánh dấu thông báo.'})
    if str(getattr(ctx.user_role,'value',ctx.user_role)).upper()!='ADMIN' and ctx.active_farm_id not in (ctx.allowed_farm_ids or set()):return MCPToolResult.error('FORBIDDEN_FARM_SCOPE')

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
                farm_id=ctx.active_farm_id,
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
        operation_kind="email_send",
        description="Đề xuất gửi email (type=email) tới email/tài khoản được phép, giữ nguyên subject/message; giải quyết người nhận trước approval. Khác notification.list đọc hộp thư. Không suy ra đã giao từ trạng thái đã gửi.",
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
        operation_kind="notification_list",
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
        operation_kind="notification_mark_read",
        description="Đánh dấu một thông báo trong hệ thống là đã đọc.",
        handler=mark_notification_read,
        input_schema=ToolInputSchema(
            properties={
                "notification_id": {"type": "string", "format":"uuid", "x-entity-collection":"notifications", "description": "UUID của thông báo"},
            },
            required=[],
        ),
        required_permission="alarm.view",
        side_effect=True,
        aliases=["system.mark_notification_read"],
        additional_search_text="đánh dấu đã đọc thông báo xóa thông báo mark notification read",
        tags=["notification", "inbox"],
    )
