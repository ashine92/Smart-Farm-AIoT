"""
Dedicated API Router for Gmail REST API Notification & IoT Alert Engine.
Handles:
1. Gmail OAuth 2.0 Web Server Flow (Least Privilege: gmail.send only)
2. Live test send (users.messages.send)
3. Deterministic Alert Rules CRUD (soil moisture, temperature thresholds, cooldown windows)
4. Email delivery history & audit log
"""

import logging
import time
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_current_user
from app.core.permissions import require_permission
from app.models.enums import NotificationChannel
from app.models.notification import Notification, NotificationDelivery
from app.models.notification_rule import NotificationRule
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.gmail_notification_service import GmailNotificationService
from app.services.google_oauth_service import GoogleOAuthService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/gmail", tags=["Gmail REST API Notifications"])


# ── Pydantic Request Schemas ──────────────────────────────────────────────

class GmailAuthorizeRequest(BaseModel):
    redirect_uri: str = Field(..., description="Callback redirect URI configured in Google Cloud Console")


class GmailCallbackRequest(BaseModel):
    code: str = Field(..., description="Authorization code from Google OAuth")
    state: str = Field(..., description="CSRF state token with gauth_ prefix")


class GmailSendTestRequest(BaseModel):
    recipient_email: str = Field(..., description="Target email address to receive test alert")
    subject: Optional[str] = Field("Kiểm thử hệ thống cảnh báo nông trại", description="Test subject")
    message: Optional[str] = Field("Đây là email kiểm thử kết nối Gmail REST API thành công từ Smart Farm AIoT.", description="Body")


class NotificationRuleCreate(BaseModel):
    rule_id: str = Field(..., description="Unique key for rule, e.g. soil_moisture_critical")
    name: str = Field(..., description="Display name for rule")
    description: Optional[str] = None
    metric: str = Field(..., description="soil_moisture | temperature | humidity | ph | ec")
    operator: str = Field(..., description="lt | lte | gt | gte | eq")
    threshold: float = Field(..., description="Numeric trigger threshold")
    duration_seconds: int = Field(300, description="Seconds metric must stay violated before triggering")
    cooldown_seconds: int = Field(1800, description="Minimum seconds between repeat email alerts")
    severity: str = Field("WARNING", description="INFO | WARNING | CRITICAL")
    enabled: bool = Field(True, description="Enable or disable rule")
    recipient_emails: List[str] = Field(default_factory=list, description="Target email addresses")


class NotificationRuleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    operator: Optional[str] = None
    threshold: Optional[float] = None
    duration_seconds: Optional[int] = None
    cooldown_seconds: Optional[int] = None
    severity: Optional[str] = None
    enabled: Optional[bool] = None
    recipient_emails: Optional[List[str]] = None


# ── OAuth Endpoints (Gmail Send Scope Only) ────────────────────────────────

@router.post("/authorize", summary="Initiate Gmail OAuth 2.0 Flow")
async def authorize_gmail(
    payload: GmailAuthorizeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Generate authorization URL with gmail.send scope only (Least Privilege)."""
    oauth_svc = GoogleOAuthService(db)
    try:
        res = await oauth_svc.create_authorization_url(
            user_id=current_user.id,
            redirect_uri=payload.redirect_uri,
            requested_scopes=[
                "https://www.googleapis.com/auth/gmail.send",
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/userinfo.profile",
                "openid",
            ],
        )
        return ApiResponse(data=res, message="Khởi tạo phiên Gmail OAuth 2.0 thành công")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.post("/callback", summary="Handle Gmail OAuth Callback")
async def callback_gmail(
    payload: GmailCallbackRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Exchange code for token and save credentials."""
    oauth_svc = GoogleOAuthService(db)
    try:
        conn = await oauth_svc.handle_callback_and_exchange(
            code=payload.code,
            state=payload.state,
            user_id=current_user.id,
        )
        info = await oauth_svc.get_connection_info(current_user.id)
        return ApiResponse(data=info, message="Xác thực Gmail OAuth thành công")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("/status", summary="Get Gmail Connection Status")
async def get_gmail_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Get active status for Gmail sending service."""
    oauth_svc = GoogleOAuthService(db)
    info = await oauth_svc.get_connection_info(current_user.id)
    if not info or not info.get("has_gmail_send"):
        return ApiResponse(
            data={"connected": False, "gmail_status": "DISCONNECTED"},
            message="Chưa kết nối dịch vụ Gmail"
        )
    return ApiResponse(data=info, message="Trạng thái dịch vụ Gmail")


@router.post("/disconnect", summary="Disconnect Gmail Service")
async def disconnect_gmail(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, bool]]:
    """Disconnect Gmail service and clear tokens."""
    oauth_svc = GoogleOAuthService(db)
    success = await oauth_svc.disconnect(current_user.id)
    return ApiResponse(data={"disconnected": success}, message="Đã ngắt kết nối Gmail")


# ── Live Send & Test Endpoints ───────────────────────────────────────────

@router.post("/send-test", summary="Send Test Alert Email via Gmail API")
async def send_test_email(
    payload: GmailSendTestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Dispatch test email via Gmail REST API users.messages.send."""
    gmail_svc = GmailNotificationService(db)
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body style="font-family: -apple-system, sans-serif; background-color: #f8fafc; padding: 20px;">
      <div style="max-width: 560px; margin: 0 auto; background: #ffffff; border-radius: 12px; border: 1px solid #e2e8f0; padding: 24px;">
        <h2 style="color: #10b981; margin-top: 0;">Smart Farm AIoT — Kiểm Thử Gmail REST API</h2>
        <p style="font-size: 14px; line-height: 1.6; color: #1e293b;">
          Xin chào <strong>{current_user.full_name or current_user.username}</strong>,
        </p>
        <p style="font-size: 14px; line-height: 1.6; color: #1e293b;">
          {payload.message}
        </p>
        <div style="background: #f1f5f9; padding: 12px 16px; border-radius: 8px; font-size: 12px; margin: 16px 0;">
          <p style="margin: 4px 0;"><strong>Thời điểm gửi:</strong> {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}</p>
          <p style="margin: 4px 0;"><strong>Phương thức:</strong> Google Gmail REST API v1 (users.messages.send)</p>
          <p style="margin: 4px 0;"><strong>Scope:</strong> https://www.googleapis.com/auth/gmail.send</p>
        </div>
        <p style="font-size: 12px; color: #64748b;">Hệ thống cảnh báo tự động IoT sẵn sàng hoạt động.</p>
      </div>
    </body>
    </html>
    """
    try:
        res = await gmail_svc.send_email(
            user_id=current_user.id,
            recipient=payload.recipient_email,
            subject=f"[TEST] {payload.subject}",
            html_body=html_content,
        )
        if res.get("status") == "sent":
            return ApiResponse(data=res, message=f"Đã gửi email thử nghiệm thành công tới {payload.recipient_email}")
        else:
            raise HTTPException(status_code=500, detail=f"Không thể gửi email: {res.get('error')}")
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Gmail send test error: {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi gửi email: {str(e)}")


# ── Alert Rules Endpoints (Deterministic Rule Engine) ────────────────────

@router.get("/rules", summary="List IoT Notification Rules")
async def list_notification_rules(
    farm_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[List[Dict[str, Any]]]:
    """Retrieve configured alert rules for sensor thresholds and equipment."""
    target_farm_id = farm_id or current_user.farm_id
    if not target_farm_id:
        return ApiResponse(data=[], message="Chưa xác định Farm ID")

    stmt = select(NotificationRule).where(NotificationRule.farm_id == target_farm_id)
    res = await db.execute(stmt)
    rules = res.scalars().all()

    rules_data = [
        {
            "id": str(r.id),
            "rule_id": r.rule_id,
            "name": r.name,
            "description": r.description,
            "metric": r.metric,
            "operator": r.operator,
            "threshold": r.threshold,
            "duration_seconds": r.duration_seconds,
            "cooldown_seconds": r.cooldown_seconds,
            "severity": r.severity,
            "enabled": r.enabled,
            "recipient_emails": r.recipient_emails,
            "last_triggered_at": r.last_triggered_at.isoformat() if r.last_triggered_at else None,
        }
        for r in rules
    ]
    return ApiResponse(data=rules_data, message=f"Đã tải {len(rules_data)} quy tắc cảnh báo")


@router.post("/rules", summary="Create IoT Notification Rule")
async def create_notification_rule(
    payload: NotificationRuleCreate,
    farm_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Create a new threshold alert rule."""
    target_farm_id = farm_id or current_user.farm_id
    if not target_farm_id:
        raise HTTPException(status_code=400, detail="Cần cung cấp farm_id để thiết lập quy tắc.")

    rule = NotificationRule(
        farm_id=target_farm_id,
        rule_id=payload.rule_id,
        name=payload.name,
        description=payload.description,
        metric=payload.metric,
        operator=payload.operator,
        threshold=payload.threshold,
        duration_seconds=payload.duration_seconds,
        cooldown_seconds=payload.cooldown_seconds,
        severity=payload.severity,
        enabled=payload.enabled,
        recipient_emails=payload.recipient_emails,
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return ApiResponse(data={"id": str(rule.id), "rule_id": rule.rule_id}, message="Đã tạo quy tắc cảnh báo mới")


@router.patch("/rules/{rule_id}", summary="Update Notification Rule")
async def update_notification_rule(
    rule_id: str,
    payload: NotificationRuleUpdate,
    farm_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, Any]]:
    """Modify threshold, cooldown or recipients of an alert rule."""
    target_farm_id = farm_id or current_user.farm_id
    stmt = select(NotificationRule).where(
        NotificationRule.farm_id == target_farm_id,
        NotificationRule.rule_id == rule_id,
    )
    res = await db.execute(stmt)
    rule = res.scalars().first()
    if not rule:
        raise HTTPException(status_code=404, detail="Không tìm thấy quy tắc cảnh báo.")

    if payload.name is not None: rule.name = payload.name
    if payload.operator is not None: rule.operator = payload.operator
    if payload.threshold is not None: rule.threshold = payload.threshold
    if payload.cooldown_seconds is not None: rule.cooldown_seconds = payload.cooldown_seconds
    if payload.severity is not None: rule.severity = payload.severity
    if payload.enabled is not None: rule.enabled = payload.enabled
    if payload.recipient_emails is not None: rule.recipient_emails = payload.recipient_emails

    db.add(rule)
    await db.commit()
    return ApiResponse(data={"id": str(rule.id), "enabled": rule.enabled}, message="Đã cập nhật quy tắc")


@router.delete("/rules/{rule_id}", summary="Delete Notification Rule")
async def delete_notification_rule(
    rule_id: str,
    farm_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[Dict[str, bool]]:
    """Delete an alert rule."""
    target_farm_id = farm_id or current_user.farm_id
    stmt = select(NotificationRule).where(
        NotificationRule.farm_id == target_farm_id,
        NotificationRule.rule_id == rule_id,
    )
    res = await db.execute(stmt)
    rule = res.scalars().first()
    if rule:
        await db.delete(rule)
        await db.commit()
    return ApiResponse(data={"deleted": True}, message=f"Đã xóa quy tắc '{rule_id}'")


@router.get("/history", summary="List Email Notification History")
async def get_email_history(
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("mcp.manage")),
) -> ApiResponse[List[Dict[str, Any]]]:
    """Retrieve history of dispatched email notifications and delivery statuses."""
    stmt = (
        select(NotificationDelivery, Notification)
        .join(Notification, NotificationDelivery.notification_id == Notification.id)
        .where(NotificationDelivery.channel == NotificationChannel.EMAIL)
        .order_by(desc(NotificationDelivery.created_at))
        .limit(limit)
    )
    res = await db.execute(stmt)
    rows = res.all()

    history = [
        {
            "id": str(deliv.id),
            "notification_id": str(notif.id),
            "title": notif.title,
            "severity": notif.severity,
            "recipient_email": deliv.recipient_email,
            "status": deliv.status,
            "attempt_count": deliv.attempt_count,
            "provider_message_id": deliv.provider_message_id,
            "created_at": deliv.created_at.isoformat() if deliv.created_at else None,
            "delivered_at": deliv.delivered_at.isoformat() if deliv.delivered_at else None,
            "error_detail": deliv.error_detail,
        }
        for deliv, notif in rows
    ]
    return ApiResponse(data=history, message="Lịch sử thông báo email")
