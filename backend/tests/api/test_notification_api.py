"""
API tests for Notifications (WS-01).
Tests tenant isolation, role-based authorization, unread badge counter, and dispatching.
"""

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import AlarmSeverity, UserRole
from app.models.farm import Farm
from app.models.user import User
from app.services.notification_service import NotificationService


def _auth_header(user_id: uuid.UUID) -> dict:
    token = create_access_token({"sub": str(user_id), "type": "access"})
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_notification_tenant_isolation(client: AsyncClient, db_session: AsyncSession):
    """Verify that a user belonging to Farm A CANNOT access notifications for Farm B."""
    farm_a = Farm(id=uuid.uuid4(), name="Farm A", location="Tien Giang", crop_type="pineapple")
    farm_b = Farm(id=uuid.uuid4(), name="Farm B", location="Tien Giang", crop_type="pineapple")
    user_a = User(
        id=uuid.uuid4(),
        username="user_farm_a",
        email="a@smartfarm.vn",
        hashed_password="fake",
        full_name="User A",
        role=UserRole.FARMER,
        is_active=True,
        farm_id=farm_a.id,
    )
    user_b = User(
        id=uuid.uuid4(),
        username="user_farm_b",
        email="b@smartfarm.vn",
        hashed_password="fake",
        full_name="User B",
        role=UserRole.FARMER,
        is_active=True,
        farm_id=farm_b.id,
    )
    db_session.add_all([farm_a, farm_b, user_a, user_b])
    await db_session.commit()

    service = NotificationService()
    await service.dispatch_event(
        db=db_session,
        farm_id=farm_b.id,
        event_type="ALERT",
        severity=AlarmSeverity.WARNING,
        title="Farm B Secret Alert",
        message="Confidential alert for Farm B only",
    )

    # User A tries to read Farm B notifications -> Expect 403 Forbidden
    resp = await client.get(
        f"/api/v1/notifications?farm_id={farm_b.id}",
        headers=_auth_header(user_a.id),
    )
    assert resp.status_code == 403
    assert "access" in resp.text.lower() or "forbidden" in resp.text.lower()


@pytest.mark.asyncio
async def test_notification_dispatch_rbac(client: AsyncClient, db_session: AsyncSession):
    """Verify that only FARM_MANAGER or ADMIN can dispatch notifications."""
    farm = Farm(id=uuid.uuid4(), name="RBAC Farm", location="Tien Giang", crop_type="pineapple")
    farmer = User(
        id=uuid.uuid4(),
        username="farmer_regular",
        email="farmer@smartfarm.vn",
        hashed_password="fake",
        full_name="Farmer Regular",
        role=UserRole.FARMER,
        is_active=True,
        farm_id=farm.id,
    )
    manager = User(
        id=uuid.uuid4(),
        username="farm_manager_user",
        email="manager@smartfarm.vn",
        hashed_password="fake",
        full_name="Farm Manager",
        role=UserRole.FARM_MANAGER,
        is_active=True,
        farm_id=farm.id,
    )
    db_session.add_all([farm, farmer, manager])
    await db_session.commit()

    dispatch_payload = {
        "farm_id": str(farm.id),
        "event_type": "PUMP_ABNORMAL",
        "severity": "critical",
        "title": "Máy bơm quá nhiệt",
        "message": "Áp suất dòng bơm tụt nhanh dưới 1.2 bar",
    }

    # 1. Farmer attempts to dispatch -> 403 Forbidden
    res_farmer = await client.post(
        "/api/v1/notifications/dispatch",
        json=dispatch_payload,
        headers=_auth_header(farmer.id),
    )
    assert res_farmer.status_code == 403

    # 2. Manager attempts to dispatch -> 201 Created
    res_mgr = await client.post(
        "/api/v1/notifications/dispatch",
        json=dispatch_payload,
        headers=_auth_header(manager.id),
    )
    assert res_mgr.status_code == 201
    data = res_mgr.json()
    assert data["title"] == "Máy bơm quá nhiệt"
    assert data["severity"] == "critical"


@pytest.mark.asyncio
async def test_notification_read_workflow(client: AsyncClient, db_session: AsyncSession):
    """Verify listing notifications, fetching unread count, and marking single/all as read."""
    farm = Farm(id=uuid.uuid4(), name="Workflow Farm", location="Tien Giang", crop_type="pineapple")
    manager = User(
        id=uuid.uuid4(),
        username="mgr_workflow",
        email="wf@smartfarm.vn",
        hashed_password="fake",
        full_name="WF Manager",
        role=UserRole.FARM_MANAGER,
        is_active=True,
        farm_id=farm.id,
    )
    db_session.add_all([farm, manager])
    await db_session.commit()

    service = NotificationService()
    notif1, _ = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="ALERT_1",
        severity=AlarmSeverity.INFO,
        title="Alert 1",
        message="Message 1",
    )
    notif2, _ = await service.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="ALERT_2",
        severity=AlarmSeverity.WARNING,
        title="Alert 2",
        message="Message 2",
    )

    # Check unread count API
    count_resp = await client.get(
        f"/api/v1/notifications/unread-count?farm_id={farm.id}",
        headers=_auth_header(manager.id),
    )
    assert count_resp.status_code == 200
    assert count_resp.json()["unread_count"] == 2

    # Mark notif1 as read
    read_resp = await client.post(
        f"/api/v1/notifications/{notif1.id}/read?farm_id={farm.id}",
        headers=_auth_header(manager.id),
    )
    assert read_resp.status_code == 200
    assert read_resp.json()["read_at"] is not None

    # Check unread count is now 1
    count_resp2 = await client.get(
        f"/api/v1/notifications/unread-count?farm_id={farm.id}",
        headers=_auth_header(manager.id),
    )
    assert count_resp2.json()["unread_count"] == 1

    # Mark all read
    all_read_resp = await client.post(
        f"/api/v1/notifications/mark-all-read?farm_id={farm.id}",
        headers=_auth_header(manager.id),
    )
    assert all_read_resp.status_code == 200
    assert all_read_resp.json()["updated_count"] == 1
