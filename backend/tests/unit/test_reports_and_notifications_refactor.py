"""
Comprehensive verification tests for:
  1. 23-Report Catalog Completeness & Category Distribution (Phase 3 & 4)
  2. Data Period Resolution (Asia/Ho_Chi_Minh) (Phase 6)
  3. Real Report Data Aggregation & DATA_PENDING Transparency (Phase 5)
  4. Admin Broadcast Notifications & Recipient Read Isolation (Phase 2)
  5. Report Schedule Execution & In-App Notification Delivery (Phase 6 & 7)
"""

import uuid
import pytest
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.enums import AlarmSeverity, NotificationChannel, UserRole
from app.models.farm import Farm
from app.models.user import User
from app.models.report_schedule import ReportSchedule, ReportScheduleExecution
from app.services.notification_service import NotificationService
from app.services.report_catalog_service import ReportCatalogService, REPORT_DEFINITIONS


@pytest.mark.asyncio
async def test_report_catalog_completeness():
    """Verify that catalog contains exactly 23 distinct reports with valid categories."""
    service = ReportCatalogService()
    catalog = service.get_catalog()

    assert len(catalog) == 23, f"Expected exactly 23 report definitions, got {len(catalog)}"

    expected_codes = [
        "TQ-01", "TQ-02",
        "SX-01", "SX-02", "SX-03", "SX-04", "SX-05", "SX-06",
        "TC-01", "TC-02", "TC-03", "TC-04", "TC-05", "TC-06",
        "IO-01", "IO-02", "IO-03", "IO-04",
        "CA-01", "CA-02",
        "TX-01", "TX-02", "TX-03",
    ]
    actual_codes = [r["code"] for r in catalog]
    assert sorted(actual_codes) == sorted(expected_codes), "All 23 report codes must be registered"

    # Category counts check
    cat_counts = {}
    for r in catalog:
        cat = r["category"]
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    assert cat_counts["OVERVIEW"] == 2
    assert cat_counts["PRODUCTION"] == 6
    assert cat_counts["FINANCIAL"] == 6
    assert cat_counts["ENVIRONMENT_IOT"] == 4
    assert cat_counts["AI_CAMERA"] == 2
    assert cat_counts["TRACEABILITY"] == 3


@pytest.mark.asyncio
async def test_report_period_resolution():
    """Verify that data period dates are properly computed in Asia/Ho_Chi_Minh."""
    service = ReportCatalogService()

    for period in ["YESTERDAY", "PREVIOUS_WEEK", "PREVIOUS_MONTH", "PREVIOUS_QUARTER"]:
        start_dt, end_dt = service.resolve_data_period(period)
        assert start_dt < end_dt, f"Start date must precede end date for {period}"
        assert start_dt.tzinfo == ZoneInfo("Asia/Ho_Chi_Minh")
        assert end_dt.tzinfo == ZoneInfo("Asia/Ho_Chi_Minh")


@pytest.mark.asyncio
async def test_report_generation_real_vs_pending(db_session: AsyncSession):
    """Verify available reports return real data while uninstalled modules return DATA_PENDING with zero fake data."""
    farm = Farm(id=uuid.uuid4(), name="Report Audit Farm", location="Tien Giang", crop_type="pineapple", area_m2=50000)
    db_session.add(farm)
    await db_session.commit()

    service = ReportCatalogService()

    # 1. Available report TQ-01
    tq01_data = await service.generate_report_data(
        db=db_session,
        farm_id=farm.id,
        report_code="TQ-01",
    )
    assert tq01_data["status"] == "AVAILABLE"
    assert "Diện tích canh tác" in tq01_data["summary_kpis"]
    assert "50,000 m²" in tq01_data["summary_kpis"]["Diện tích canh tác"]

    # 2. Module pending report TC-02 (Treasury Cash Ledger)
    tc02_data = await service.generate_report_data(
        db=db_session,
        farm_id=farm.id,
        report_code="TC-02",
    )
    assert tc02_data["status"] == "DATA_PENDING"
    assert "Chưa đủ dữ liệu thực tế" in tc02_data["dependency_note"]
    assert tc02_data["summary_kpis"] == {}  # Zero fake metrics!


@pytest.mark.asyncio
async def test_admin_broadcast_notification_and_read_isolation(db_session: AsyncSession):
    """Verify admin broadcast dispatches isolated records per recipient with independent read tracking."""
    farm = Farm(id=uuid.uuid4(), name="Broadcast Farm", location="Dong Nai", crop_type="pepper")
    admin = User(id=uuid.uuid4(), username="admin_broadcaster", full_name="Admin Broadcaster", email="admin_broadcaster@test.com", hashed_password="hash", role=UserRole.ADMIN, is_active=True, farm_id=farm.id)
    user1 = User(id=uuid.uuid4(), username="worker1", full_name="Worker 1", email="worker1@test.com", hashed_password="hash", role=UserRole.FARMER, is_active=True, farm_id=farm.id)
    user2 = User(id=uuid.uuid4(), username="worker2", full_name="Worker 2", email="worker2@test.com", hashed_password="hash", role=UserRole.FARMER, is_active=True, farm_id=farm.id)
    db_session.add_all([farm, admin, user1, user2])
    await db_session.commit()

    notif_service = NotificationService()

    # Admin broadcasts to specific users
    result = await notif_service.broadcast_admin_notification(
        db=db_session,
        admin_user=admin,
        title="Thông báo khẩn cấp bão số 5",
        message="Vui lòng chằng chống nhà lưới và kiểm tra hệ thống thoát nước.",
        event_type="SYSTEM",
        severity=AlarmSeverity.CRITICAL,
        audience_type="SPECIFIC_USERS",
        target_user_ids=[user1.id, user2.id],
        channels=[NotificationChannel.IN_APP],
    )

    assert result["status"] == "DISPATCHED"
    assert result["recipient_count"] == 2
    broadcast_id = result["broadcast_id"]

    # Verify user1 has unread notification
    u1_notifs = await notif_service.get_user_notifications(db=db_session, user_id=user1.id, unread_only=True)
    assert len(u1_notifs) == 1
    assert u1_notifs[0].title == "Thông báo khẩn cấp bão số 5"

    # User 1 marks as read
    await notif_service.mark_as_read(db=db_session, notification_id=u1_notifs[0].id, user_id=user1.id)

    # User 1 has 0 unread, but User 2 still has 1 unread!
    u1_unread = await notif_service.get_unread_count(db=db_session, user_id=user1.id)
    u2_unread = await notif_service.get_unread_count(db=db_session, user_id=user2.id)
    assert u1_unread == 0
    assert u2_unread == 1

    # Check broadcast history aggregation
    history = await notif_service.get_broadcast_history(db=db_session)
    bc_entry = next((h for h in history if h["broadcast_id"] == broadcast_id), None)
    assert bc_entry is not None
    assert bc_entry["total_recipients"] == 2
    assert bc_entry["read_count"] == 1
    assert bc_entry["read_rate"] == 50.0


@pytest.mark.asyncio
async def test_periodic_schedule_execution_and_notification(db_session: AsyncSession):
    """Verify schedule execution creates report snapshot and notifies recipients in-app."""
    farm = Farm(id=uuid.uuid4(), name="Scheduled Farm", location="Dak Lak", crop_type="coffee")
    admin = User(id=uuid.uuid4(), username="manager_sch", full_name="Manager Schedule", email="manager_sch@test.com", hashed_password="hash", role=UserRole.ADMIN, is_active=True, farm_id=farm.id)
    db_session.add_all([farm, admin])
    await db_session.commit()

    # Create schedule
    schedule = ReportSchedule(
        report_code="TQ-01",
        report_name="Tổng quan trang trại",
        farm_id=farm.id,
        data_period="PREVIOUS_WEEK",
        frequency="WEEKLY",
        channels=["IN_APP"],
        recipient_ids=[str(admin.id)],
        status="ACTIVE",
        created_by_id=admin.id,
    )
    db_session.add(schedule)
    await db_session.commit()
    await db_session.refresh(schedule)

    catalog_service = ReportCatalogService()
    execution = await catalog_service.execute_schedule(db=db_session, schedule_id=schedule.id)

    assert execution.status == "SUCCESS"
    assert execution.recipient_count == 1
    assert execution.data_period_start is not None
    assert execution.data_period_end is not None

    # Check schedule updated
    assert schedule.last_status == "SUCCESS"
    assert schedule.last_run_at is not None
    assert schedule.next_run_at is not None

    # Check In-App notification generated for the recipient
    notif_service = NotificationService()
    admin_notifs = await notif_service.get_user_notifications(db=db_session, user_id=admin.id)
    report_notifs = [n for n in admin_notifs if n.event_type == "REPORT"]
    assert len(report_notifs) >= 1
    assert "TQ-01" in report_notifs[0].title
