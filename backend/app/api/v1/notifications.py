"""
Notification API endpoints.
Provides notification inbox, badge counting, read state transitions, and admin broadcast management.
"""

import uuid
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.notification import (
    NotificationOut,
    NotificationDispatchIn,
    BroadcastNotificationIn,
    UnreadCountOut,
)
from app.schemas.notification_settings import (
    NotificationSettingsResponse,
    NotificationSettingsUpdate,
)
from app.services.notification_service import NotificationService
from app.services.notification_settings_service import NotificationSettingsService

router = APIRouter(prefix="/notifications", tags=["notifications"])
notification_service = NotificationService()
settings_service = NotificationSettingsService()


@router.get("", response_model=List[NotificationOut])
async def list_notifications(
    farm_id: Optional[uuid.UUID] = Query(None, description="Optional Farm ID filter"),
    event_type: Optional[str] = Query(None, description="Optional event type filter"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    unread_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve notifications scoped to the current user with optional farm and type filtering."""
    if farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(farm_id, current_user, db)

    return await notification_service.get_user_notifications(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
        event_type=event_type,
        limit=limit,
        offset=offset,
        unread_only=unread_only,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
async def get_unread_count(
    farm_id: Optional[uuid.UUID] = Query(None, description="Optional Farm ID filter"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve fast badge counter for unread notifications."""
    if farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(farm_id, current_user, db)

    count = await notification_service.get_unread_count(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
    )
    return UnreadCountOut(farm_id=farm_id, unread_count=count)


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_notification_read(
    notification_id: uuid.UUID,
    farm_id: Optional[uuid.UUID] = Query(None, description="Optional Farm ID filter"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marks a single notification as read."""
    if farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(farm_id, current_user, db)

    notif = await notification_service.mark_as_read(
        db=db,
        notification_id=notification_id,
        user_id=current_user.id,
        farm_id=farm_id,
    )
    if not notif:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thông báo không tìm thấy hoặc bạn không có quyền truy cập.",
        )
    return notif


@router.post("/mark-all-read")
async def mark_all_notifications_read(
    farm_id: Optional[uuid.UUID] = Query(None, description="Optional Farm ID filter"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marks all unread notifications as read for current user."""
    if farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(farm_id, current_user, db)

    updated_count = await notification_service.mark_all_as_read(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
    )
    return {"message": "Tất cả thông báo đã được đánh dấu đã đọc", "updated_count": updated_count}


@router.post("/dispatch", response_model=NotificationOut, status_code=status.HTTP_201_CREATED)
async def dispatch_notification(
    payload: NotificationDispatchIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Dispatches a notification event. Requires FARM_MANAGER or ADMIN role."""
    if current_user.role not in [UserRole.ADMIN, UserRole.FARM_MANAGER]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản lý trang trại và Quản trị viên mới được gửi thông báo thủ công.",
        )
    await require_farm_access(payload.farm_id, current_user, db)

    notif, _ = await notification_service.dispatch_event(
        db=db,
        farm_id=payload.farm_id,
        event_type=payload.event_type,
        severity=payload.severity,
        title=payload.title,
        message=payload.message,
        event_id=payload.event_id,
        zone_id=payload.zone_id,
        recipient_id=payload.recipient_id,
        metadata=payload.metadata_json,
        channels=payload.channels,
    )
    return notif


# ── ADMIN BROADCAST MANAGEMENT ─────────────────────────────────────────────

@router.post("/admin/broadcast", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def broadcast_notification(
    payload: BroadcastNotificationIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Phát hành thông báo hệ thống dành riêng cho Admin.
    Hỗ trợ phát hành tới: Tất cả người dùng, Theo vai trò, Theo nông trại, hoặc Danh sách người dùng cụ thể.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ người dùng có quyền Quản trị viên (Admin) mới được tạo và phát hành thông báo hệ thống.",
        )

    result = await notification_service.broadcast_admin_notification(
        db=db,
        admin_user=current_user,
        title=payload.title,
        message=payload.message,
        event_type=payload.event_type,
        severity=payload.severity,
        audience_type=payload.audience_type,
        target_role=payload.target_role,
        target_farm_id=payload.target_farm_id,
        target_user_ids=payload.target_user_ids,
        channels=payload.channels,
        action_url=payload.action_url,
    )
    return result


@router.get("/admin/broadcasts", response_model=List[Dict[str, Any]])
async def list_broadcast_history(
    limit: int = Query(30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Xem lịch sử phát hành thông báo hệ thống kèm thống kê tỷ lệ người nhận và đã đọc."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ người dùng có quyền Quản trị viên (Admin) mới được xem lịch sử phát hành thông báo.",
        )

    return await notification_service.get_broadcast_history(db=db, limit=limit)


# ── NOTIFICATION SETTINGS (MODULE A) ──────────────────────────────────────

@router.get("/settings", response_model=Dict[str, Any])
async def get_notification_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve 6-group notification settings for the authenticated user."""
    settings = await settings_service.get_or_create_settings(db, current_user.id)
    return settings.to_dict()


@router.patch("/settings", response_model=Dict[str, Any])
async def update_notification_settings(
    payload: NotificationSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update notification preferences for one or more functional groups."""
    settings = await settings_service.update_settings(db, current_user.id, payload)
    return settings.to_dict()


@router.post("/settings/reset", response_model=Dict[str, Any])
async def reset_notification_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reset user notification preferences back to default system settings."""
    settings = await settings_service.reset_settings(db, current_user.id)
    return settings.to_dict()

