import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.user import User
from app.models.farm import Farm
from app.models.batch import FarmBatch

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

async def _create_batch(db: AsyncSession, farm_id: uuid.UUID) -> FarmBatch:
    batch = FarmBatch(
        id=uuid.uuid4(),
        batch_code=f"B{uuid.uuid4().hex[:4]}",
        name="Test Batch",
        farm_id=farm_id,
        status="PLANNING"
    )
    db.add(batch)
    await db.flush()
    return batch

@pytest.mark.asyncio
async def test_traceability_read_success(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    batch = await _create_batch(db_session, farm.id)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    await db_session.commit()

    resp = await client.get(
        f"/api/v1/batches/?farm_id={farm.id}",
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 200
    assert len(resp.json()) >= 1

@pytest.mark.asyncio
async def test_traceability_read_forbidden(client: AsyncClient, db_session: AsyncSession):
    farm1 = await _create_farm(db_session)
    farm2 = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm1.id)
    await db_session.commit()

    resp = await client.get(
        f"/api/v1/batches/?farm_id={farm2.id}",
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 403

@pytest.mark.asyncio
async def test_farmer_manage_batch_success(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "batch_code": f"B{uuid.uuid4().hex[:4]}",
        "name": "New Batch",
        "farm_id": str(farm.id),
        "status": "PLANNING"
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=payload,
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 201

@pytest.mark.asyncio
async def test_expert_forbidden_manage_batch(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    expert = await _create_user(db_session, role=UserRole.AGRICULTURAL_EXPERT, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "batch_code": f"B{uuid.uuid4().hex[:4]}",
        "name": "Expert Batch",
        "farm_id": str(farm.id),
        "status": "PLANNING"
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=payload,
        headers=_make_token(str(expert.id))
    )
    assert resp.status_code == 403

@pytest.mark.asyncio
async def test_manage_batch_out_of_scope(client: AsyncClient, db_session: AsyncSession):
    farm1 = await _create_farm(db_session)
    farm2 = await _create_farm(db_session)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm1.id)
    await db_session.commit()

    payload = {
        "batch_code": f"B{uuid.uuid4().hex[:4]}",
        "name": "Scope Batch",
        "farm_id": str(farm2.id),
        "status": "PLANNING"
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=payload,
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 403
