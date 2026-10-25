"""
Unit tests for NotificationService (WS-01).
Tests idempotency, multi-channel creation, email sandbox logging, and read state transitions.
"""

import uuid
import pytest
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import AlarmSeverity, NotificationChannel, NotificationDeliveryStatus, UserRole
from app.models.farm import Farm
from app.models.user import User
from app.services.notification_service import NotificationService, email_sandbox


@pytest.mark.asyncio
async def test_notification_dispatch_idempotency(db_session: AsyncSession):
    """Verify that duplicate event_ids within the same farm do NOT create duplicate notifications."""
    farm = Farm(id=uuid.uuid4(), name="Idempotency Test Farm", location="Tien Giang", crop_type="pineapple")
    db_session.add(farm)
    await db_session.commit()

    service = NotificationService()
    event_id = "TELEMETRY_ANOMALY_SOIL_12345"

    # First dispatch
    notif1, is_new1 = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="TELEMETRY_ANOMALY",
        severity=AlarmSeverity.WARNING,
        title="Cảnh báo độ ẩm đất thấp",
        message="Độ ẩm đất đo được 42% (ngưỡng tối thiểu 50%)",
        event_id=event_id,
    )
    assert is_new1 is True
    assert notif1.id is not None
    assert notif1.event_id == event_id

    # Second dispatch with identical event_id
    notif2, is_new2 = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="TELEMETRY_ANOMALY",
        severity=AlarmSeverity.WARNING,
        title="Cảnh báo độ ẩm đất thấp (lặp lại)",
        message="Độ ẩm đất đo được 42%",
        event_id=event_id,
    )
    assert is_new2 is False
    assert notif2.id == notif1.id  # Reused same instance, no duplicate


@pytest.mark.asyncio
async def test_multi_channel_delivery_and_email_sandbox(db_session: AsyncSession):
    """Verify multi-channel dispatch creates IN_APP, WEBSOCKET, and EMAIL records."""
    email_sandbox.clear()

    farm = Farm(id=uuid.uuid4(), name="Channel Test Farm", location="Tien Giang", crop_type="pineapple")
    user = User(
        id=uuid.uuid4(),
        username="farmer_chan",
        email="farmer_chan@smartfarm.vn",
        hashed_password="fake",
        full_name="Nguyễn Văn Kênh",
        role=UserRole.FARMER,
        is_active=True,
        farm_id=farm.id,
    )
    db_session.add_all([farm, user])
    await db_session.commit()

    service = NotificationService()
    notif, is_new = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="FAO56_DEFICIT",
        severity=AlarmSeverity.CRITICAL,
        title="Cạn kiệt nước tầng rễ",
        message="Cán cân ẩm độ thiếu hụt 18mm, khuyến nghị tưới bổ sung.",
        recipient_id=user.id,
        channels=[NotificationChannel.IN_APP, NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL],
        sync_dispatch=True,
    )

    assert is_new is True
    assert len(notif.deliveries) == 3

    channels_present = {d.channel for d in notif.deliveries}
    assert NotificationChannel.IN_APP in channels_present
    assert NotificationChannel.WEBSOCKET in channels_present
    assert NotificationChannel.EMAIL in channels_present

    # Check email sandbox captured the email
    assert len(email_sandbox.sent_emails) >= 1
    captured = email_sandbox.sent_emails[0]
    assert captured["recipient"] == "farmer_chan@smartfarm.vn"
    assert "Cạn kiệt nước tầng rễ" in captured["subject"]
    assert "Smart Farm AIoT" in captured["html_body"]


@pytest.mark.asyncio
async def test_unread_count_and_mark_read(db_session: AsyncSession):
    """Verify unread counter and read transition."""
    farm = Farm(id=uuid.uuid4(), name="Read State Farm", location="Tien Giang", crop_type="pineapple")
    user = User(
        id=uuid.uuid4(),
        username="manager_read",
        email="manager@smartfarm.vn",
        hashed_password="fake",
        full_name="Trần Quản Lý",
        role=UserRole.FARM_MANAGER,
        is_active=True,
        farm_id=farm.id,
    )
    db_session.add_all([farm, user])
    await db_session.commit()

    service = NotificationService()
    notif1, _ = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="SYS_01",
        severity=AlarmSeverity.INFO,
        title="Thông báo 1",
        message="Nội dung 1",
        recipient_id=user.id,
        channels=[NotificationChannel.IN_APP],
    )
    notif2, _ = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="SYS_02",
        severity=AlarmSeverity.WARNING,
        title="Thông báo 2",
        message="Nội dung 2",
        recipient_id=user.id,
        channels=[NotificationChannel.IN_APP],
    )

    initial_unread = await service.get_unread_count(db_session, user.id, farm.id)
    assert initial_unread == 2

    # Mark 1 as read
    marked = await service.mark_as_read(db_session, notif1.id, user.id, farm.id)
    assert marked is not None
    assert marked.read_at is not None

    after_unread = await service.get_unread_count(db_session, user.id, farm.id)
    assert after_unread == 1

    # Mark all read
    marked_count = await service.mark_all_as_read(db_session, user.id, farm.id)
    assert marked_count == 1
    final_unread = await service.get_unread_count(db_session, user.id, farm.id)
    assert final_unread == 0
