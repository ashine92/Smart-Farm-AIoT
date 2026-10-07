import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.user import User
from app.models.farm import Farm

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

async def _create_farm(db: AsyncSession, name: str = "Test Farm") -> Farm:
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Test Location",
        crop_type="pineapple",
    )
    db.add(farm)
    await db.flush()
    return farm

@pytest.mark.asyncio
async def test_admin_export_report_success(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    admin = await _create_user(db_session, role=UserRole.ADMIN)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "FARM_OVERVIEW",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-12-31T23:59:59Z",
        "format": "PDF"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(admin.id))
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"

@pytest.mark.asyncio
async def test_farmer_forbidden_export(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "FARM_OVERVIEW",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-12-31T23:59:59Z",
        "format": "CSV"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 403

@pytest.mark.asyncio
async def test_expert_export_report_success(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    expert = await _create_user(db_session, role=UserRole.AGRICULTURAL_EXPERT, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "CULTIVATION_ACTIVITY",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-12-31T23:59:59Z",
        "format": "CSV"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(expert.id))
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/csv; charset=utf-8"

@pytest.mark.asyncio
async def test_invalid_date_range(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    admin = await _create_user(db_session, role=UserRole.ADMIN)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "FARM_OVERVIEW",
        "from_date": "2026-12-31T23:59:59Z",
        "to_date": "2026-01-01T00:00:00Z",  # Invalid
        "format": "PDF"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(admin.id))
    )
    assert resp.status_code == 422
