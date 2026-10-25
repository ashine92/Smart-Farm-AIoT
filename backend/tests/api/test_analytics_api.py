"""
API Integration tests for Farm Analytics endpoints.
"""

import uuid
from unittest.mock import AsyncMock, patch
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User


def _make_token(user_id: str) -> dict:
    token = create_access_token({"sub": user_id, "type": "access"})
    return {"Authorization": f"Bearer {token}"}


async def _create_user(db: AsyncSession, role: UserRole = UserRole.FARMER, farm_id: uuid.UUID | None = None) -> User:
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:8]}@test.com",
        hashed_password="$2b$12$fakehash",
        full_name="Test User",
        role=role,
        is_active=True,
        farm_id=farm_id,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_farm(db: AsyncSession, name: str = "Test Pineapple Farm") -> Farm:
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Long An, Vietnam",
        crop_type="pineapple",
        latitude=10.5,
        longitude=106.3,
        area_m2=5000.0,
    )
    db.add(farm)
    await db.flush()
    return farm


MOCK_HW_HISTORY = {
    "source": "thingsboard",
    "items": [
        {
            "timestamp": 1729840000000,
            "recorded_at": "25-10-2026 14:00:00",
            "iso_timestamp": "2026-10-25T14:00:00+07:00",
            "devices_reported": ["Node_1"],
            "temperature": 28.5,
            "humidity": 75.2,
            "soil_moisture": 68.0,
            "soil_temperature": 27.1,
            "ph": 5.8,
            "ec": 1.2,
            "npk_n": 45.0,
            "npk_p": 25.0,
            "npk_k": 55.0,
            "light": 15000.0,
            "pump": 0.0,
        },
        {
            "timestamp": 1729841000000,
            "recorded_at": "25-10-2026 14:15:00",
            "iso_timestamp": "2026-10-25T14:15:00+07:00",
            "devices_reported": ["Node_1"],
            "temperature": 29.0,
            "humidity": 74.0,
            "soil_moisture": 67.5,
            "soil_temperature": 27.3,
            "ph": 5.8,
            "ec": 1.2,
            "npk_n": 45.0,
            "npk_p": 25.0,
            "npk_k": 55.0,
            "light": 18000.0,
            "pump": 1.0,
        },
    ],
    "latest": {},
    "devices": [],
    "is_device_active": True,
}


@pytest.mark.asyncio
async def test_analytics_overview_unauthorized(client: AsyncClient):
    resp = await client.get("/api/v1/analytics/overview")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_analytics_overview_admin(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    admin = await _create_user(db_session, role=UserRole.ADMIN, farm_id=farm.id)
    await db_session.commit()

    with patch("app.api.v1.analytics.get_hardware_history", new_callable=AsyncMock) as mock_hw, \
         patch("app.api.v1.irrigation.get_dashboard_recommendation", new_callable=AsyncMock) as mock_rec:
        mock_hw.return_value = MOCK_HW_HISTORY
        mock_rec.return_value = None

        resp = await client.get(
            f"/api/v1/analytics/overview?farm_id={farm.id}",
            headers=_make_token(str(admin.id)),
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "data" in data
    assert "metrics" in data["data"]
    assert "temperature" in data["data"]["metrics"]
    assert data["data"]["metrics"]["temperature"]["mean"] == 28.75
    assert "pump_summary" in data["data"]


@pytest.mark.asyncio
async def test_analytics_detail_farmer(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    await db_session.commit()

    with patch("app.api.v1.analytics.get_hardware_history", new_callable=AsyncMock) as mock_hw:
        mock_hw.return_value = MOCK_HW_HISTORY
        resp = await client.get(
            f"/api/v1/analytics/detail?farm_id={farm.id}&limit=50",
            headers=_make_token(str(farmer.id)),
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "items" in data
    assert len(data["items"]) == 2
    assert "metrics_stats" in data
    assert "correlations" in data
    assert "anomalies" in data
    assert "irrigation_events" in data


@pytest.mark.asyncio
async def test_analytics_ai_insights(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "notes": "Phân tích tự động",
    }
    with patch("app.api.v1.analytics.get_hardware_history", new_callable=AsyncMock) as mock_hw, \
         patch("app.api.v1.irrigation.get_dashboard_recommendation", new_callable=AsyncMock) as mock_rec:
        mock_hw.return_value = MOCK_HW_HISTORY
        mock_rec.return_value = None
        resp = await client.post(
            "/api/v1/analytics/ai-insights",
            json=payload,
            headers=_make_token(str(farmer.id)),
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "environment_summary" in data
    assert "notable_trends" in data
    assert "anomalies_detected" in data
    assert "irrigation_evaluation" in data
    assert "action_recommendations" in data
