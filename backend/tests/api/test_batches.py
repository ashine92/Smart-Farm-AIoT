"""
Automated tests for WS-06 Agricultural Product Traceability.
Tests batch creation, date validation, duplicate batch code rejection,
timeline events, dynamic QR code generation, and public consumer verification portal.
"""

from datetime import date, datetime, timezone, timedelta
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.user import User
from app.models.farm import Farm
from app.models.batch import FarmBatch, BatchTimelineEvent
from app.models.vietgap import VietGAPC3ProductionSales


def _make_token(user_id: str) -> dict:
    token = create_access_token({"sub": user_id, "type": "access"})
    return {"Authorization": f"Bearer {token}"}


async def _create_user(db: AsyncSession, role: UserRole = UserRole.FARMER, farm_id: uuid.UUID | None = None) -> User:
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:8]}@test.com",
        hashed_password="$2b$12$fakehash",
        full_name="Nguyễn Văn Quản Lý",
        role=role,
        is_active=True,
        farm_id=farm_id,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_farm(db: AsyncSession, name: str = "Trang Trại Dứa MD2 Tân Phước") -> Farm:
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Tân Phước, Tiền Giang",
        crop_type="pineapple",
        area_m2=120000.0,
    )
    db.add(farm)
    await db.flush()
    return farm


async def _create_batch(db: AsyncSession, farm_id: uuid.UUID) -> FarmBatch:
    now = datetime.now(timezone.utc)
    batch = FarmBatch(
        id=uuid.uuid4(),
        batch_code=f"MD2-TP-{uuid.uuid4().hex[:6].upper()}",
        name="Lô Dứa MD2 Canh Tác Theo VietGAP",
        farm_id=farm_id,
        status="PLANNING",
        seed_date=now - timedelta(days=200),
        harvest_date=now + timedelta(days=220),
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

    now = datetime.now(timezone.utc)
    payload = {
        "batch_code": f"B{uuid.uuid4().hex[:6].upper()}",
        "name": "New Batch",
        "farm_id": str(farm.id),
        "status": "PLANNING",
        "seed_date": (now - timedelta(days=30)).isoformat(),
        "harvest_date": (now + timedelta(days=390)).isoformat(),
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=payload,
        headers=_make_token(str(farmer.id))
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["batch_code"] == payload["batch_code"]


@pytest.mark.asyncio
async def test_expert_forbidden_manage_batch(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    expert = await _create_user(db_session, role=UserRole.AGRICULTURAL_EXPERT, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "batch_code": f"B{uuid.uuid4().hex[:6]}",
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
        "batch_code": f"B{uuid.uuid4().hex[:6]}",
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


@pytest.mark.asyncio
async def test_batch_duplicate_code_rejected(client: AsyncClient, db_session: AsyncSession):
    """Verify duplicate batch code returns HTTP 400 Bad Request."""
    farm = await _create_farm(db_session)
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)
    batch = await _create_batch(db_session, farm.id)
    await db_session.commit()

    duplicate_payload = {
        "batch_code": batch.batch_code,
        "name": "Trùng lặp mã lô",
        "farm_id": str(farm.id),
        "status": "PLANNING",
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=duplicate_payload,
        headers=_make_token(str(manager.id))
    )
    assert resp.status_code == 400
    assert "đã tồn tại" in resp.text.lower() or "exists" in resp.text.lower()


@pytest.mark.asyncio
async def test_batch_invalid_date_ordering(client: AsyncClient, db_session: AsyncSession):
    """Verify seed_date > harvest_date returns HTTP 422 Unprocessable Entity."""
    farm = await _create_farm(db_session)
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)
    await db_session.commit()

    now = datetime.now(timezone.utc)
    invalid_payload = {
        "batch_code": f"INV-{uuid.uuid4().hex[:6].upper()}",
        "name": "Lô ngày thu hoạch trước xuống giống",
        "farm_id": str(farm.id),
        "status": "PLANNING",
        "seed_date": now.isoformat(),
        "harvest_date": (now - timedelta(days=10)).isoformat(),  # Invalid
    }

    resp = await client.post(
        "/api/v1/batches/",
        json=invalid_payload,
        headers=_make_token(str(manager.id))
    )
    assert resp.status_code == 422


async def _publish_batch(client: AsyncClient, db: AsyncSession, farm: Farm, batch: FarmBatch) -> None:
    """Publish a batch through the API, backed by one user-confirmed C.3 record."""
    farmer = await _create_user(db, role=UserRole.FARMER, farm_id=farm.id)
    record = VietGAPC3ProductionSales(
        id=uuid.uuid4(),
        farm_id=farm.id,
        batch_id=batch.id,
        plot_reference="Lô A1",
        activity_date=date.today(),
        verification_status="VERIFIED",
        created_by_user_id=farmer.id,
    )
    db.add(record)
    await db.commit()
    resp = await client.post(
        f"/api/v1/batches/{batch.id}/publication",
        json={"enabled": True, "c3_record_ids": [str(record.id)]},
        headers=_make_token(str(farmer.id)),
    )
    assert resp.status_code == 200, resp.text


@pytest.mark.asyncio
async def test_dynamic_qr_code_generation(client: AsyncClient, db_session: AsyncSession):
    """The QR image is available only after the batch has been published."""
    farm = await _create_farm(db_session)
    batch = await _create_batch(db_session, farm.id)
    await db_session.commit()

    url = f"/api/v1/batches/{batch.batch_code}/qr"
    assert (await client.get(url)).status_code == 404

    await _publish_batch(client, db_session, farm, batch)
    resp = await client.get(url)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"
    # Verify PNG magic number bytes
    assert resp.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(resp.content) > 500


@pytest.mark.asyncio
async def test_public_consumer_traceability_portal(client: AsyncClient, db_session: AsyncSession):
    """The public portal shows published, user-confirmed records and claims no certification."""
    farm = await _create_farm(db_session, name="Hợp Tác Xã Dứa MD2 Tân Lập")
    batch = await _create_batch(db_session, farm.id)
    db_session.add(BatchTimelineEvent(
        id=uuid.uuid4(),
        batch_id=batch.id,
        step_name="Ghi chú nội bộ",
        description="Không công khai",
        event_date=datetime.now(timezone.utc),
        is_completed=True,
    ))
    await db_session.commit()

    # Public endpoint called WITHOUT Authorization header
    url = f"/api/v1/batches/{batch.batch_code}/public"
    assert (await client.get(url)).status_code == 404

    await _publish_batch(client, db_session, farm, batch)
    resp = await client.get(url)
    assert resp.status_code == 200
    data = resp.json()

    assert data["batch_code"] == batch.batch_code
    assert data["product_name"] == batch.name
    assert data["producer_name"] == farm.name
    assert data["certifications"] == []
    assert len(data["timeline"]) == 1
    assert "Ghi chú nội bộ" not in resp.text
