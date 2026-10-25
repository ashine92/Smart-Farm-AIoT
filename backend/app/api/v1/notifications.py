"""
Notification API endpoints.
Provides notification inbox, badge counting, read state transitions, and manual dispatch.
"""

import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.notification import NotificationOut, NotificationDispatchIn, NotificationDeliveryOut, UnreadCountOut
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])
notification_service = NotificationService()


@router.get("", response_model=List[NotificationOut])
async def list_notifications(
    farm_id: uuid.UUID = Query(..., description="Target Farm ID"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    unread_only: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve notifications scoped to the current user and farm."""
    await require_farm_access(farm_id, current_user, db)
    return await notification_service.get_user_notifications(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
        limit=limit,
        offset=offset,
        unread_only=unread_only,
    )


@router.get("/unread-count", response_model=UnreadCountOut)
async def get_unread_count(
    farm_id: uuid.UUID = Query(..., description="Target Farm ID"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve fast badge counter for unread notifications."""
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
    farm_id: uuid.UUID = Query(..., description="Target Farm ID"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marks a single notification as read."""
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
            detail="Notification not found or access denied.",
        )
    return notif


@router.post("/mark-all-read")
async def mark_all_notifications_read(
    farm_id: uuid.UUID = Query(..., description="Target Farm ID"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Marks all unread notifications as read for current user."""
    await require_farm_access(farm_id, current_user, db)
    updated_count = await notification_service.mark_all_as_read(
        db=db,
        user_id=current_user.id,
        farm_id=farm_id,
    )
    return {"message": "All notifications marked as read", "updated_count": updated_count}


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
            detail="Only Farm Managers and Admins can manually dispatch notifications.",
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
