"""
Automated Integration and Unit Tests for WS-05: Market Price Intelligence & Deterministic Pricing.
Tests market data ingestion, unit/currency normalization, outlier/stale data protection,
deterministic cost-plus/market pricing, approval workflows, audit trails, and tenant isolation.
"""

import uuid
from datetime import datetime, timedelta, timezone
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.pricing import MarketPriceObservation, PriceRecommendation
from app.models.user import User
from app.services.pricing_service import PricingService


def _make_token(user_id: str) -> dict:
    token = create_access_token({"sub": user_id, "type": "access"})
    return {"Authorization": f"Bearer {token}"}


async def _create_user(
    db: AsyncSession,
    role: UserRole = UserRole.FARM_MANAGER,
    farm_id: uuid.UUID | None = None,
) -> User:
    user = User(
        id=uuid.uuid4(),
        username=f"pricing_user_{uuid.uuid4().hex[:8]}",
        email=f"pricing_{uuid.uuid4().hex[:8]}@test.com",
        hashed_password="$2b$12$fakehash",
        full_name="Nguyễn Văn Quản Lý",
        role=role,
        is_active=True,
        farm_id=farm_id,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_farm(db: AsyncSession, name: str = "Nông Trường Dứa MD2 Long Mỹ") -> Farm:
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Long Mỹ, Hậu Giang",
        area_m2=15000.0,
        crop_type="pineapple",
    )
    db.add(farm)
    await db.flush()
    return farm


# -----------------------------------------------------------------------------
# Unit Tests for Pure Domain Pricing Service
# -----------------------------------------------------------------------------

def test_unit_normalization():
    # 1 tấn = 1000 kg -> 20,000,000 VND / 1000 = 20,000 VND/kg
    assert PricingService.normalize_unit_price(20000000, "tấn") == 20000.0
    # 1 yến = 10 kg -> 200,000 VND / 10 = 20,000 VND/kg
    assert PricingService.normalize_unit_price(200000, "yến") == 20000.0
    # 1 quả = 1.5 kg -> 30,000 VND / 1.5 = 20,000 VND/kg
    assert PricingService.normalize_unit_price(30000, "quả") == 20000.0
    # kg
    assert PricingService.normalize_unit_price(18500, "kg") == 18500.0


def test_outlier_and_stale_filtering():
    now = datetime.now(timezone.utc)
    obs_valid_1 = MarketPriceObservation(
        id=uuid.uuid4(),
        source_id="FEED_1",
        source_name="Bản tin Hậu Giang",
        product="pineapple",
        variety="MD2",
        grade="Grade A",
        region="ĐBSCL",
        market_level="farmgate",
        price_min=18000,
        price_max=22000,
        price_typical=20000,
        currency="VND",
        unit="kg",
        verification_status="verified",
        published_at=now - timedelta(days=2),
        is_test_fixture=True,
    )
    obs_valid_2 = MarketPriceObservation(
        id=uuid.uuid4(),
        source_id="FEED_2",
        source_name="Bản tin Tiền Giang",
        product="pineapple",
        variety="MD2",
        grade="Grade A",
        region="ĐBSCL",
        market_level="farmgate",
        price_min=20000,
        price_max=24000,
        price_typical=22000,
        currency="VND",
        unit="kg",
        verification_status="verified",
        published_at=now - timedelta(days=5),
        is_test_fixture=True,
    )
    # Stale observation (> 30 days)
    obs_stale = MarketPriceObservation(
        id=uuid.uuid4(),
        source_id="FEED_OLD",
        source_name="Bản tin cũ",
        product="pineapple",
        variety="MD2",
        grade="Grade A",
        region="ĐBSCL",
        market_level="farmgate",
        price_min=10000,
        price_max=12000,
        price_typical=11000,
        currency="VND",
        unit="kg",
        verification_status="verified",
        published_at=now - timedelta(days=45),
        is_test_fixture=True,
    )
    # Extreme outlier (500,000 VND/kg)
    obs_outlier = MarketPriceObservation(
        id=uuid.uuid4(),
        source_id="FEED_NOISE",
        source_name="Nhiễu dữ liệu",
        product="pineapple",
        variety="MD2",
        grade="Grade A",
        region="ĐBSCL",
        market_level="farmgate",
        price_min=450000,
        price_max=550000,
        price_typical=500000,
        currency="VND",
        unit="kg",
        verification_status="verified",
        published_at=now - timedelta(days=1),
        is_test_fixture=True,
    )

    all_obs = [obs_valid_1, obs_valid_2, obs_stale, obs_outlier]
    ref_price, valid, discards = PricingService.calculate_market_reference(
        all_obs, variety="MD2", grade="Grade A", max_age_days=30, now=now
    )

    assert len(valid) == 2
    assert ref_price == 21000.0  # Average of 20,000 and 22,000
    assert any("đã cũ" in d for d in discards)
    assert any("ngoại lai" in d for d in discards)


def test_deterministic_price_calculation_and_floor_guarantee():
    # cost_floor = 12,000 VND/kg, logistics = 2,500 VND/kg -> floor_price = 14,500 VND/kg
    # min_margin = 20% -> cost_plus = 14,500 * 1.2 = 17,400 -> suggested = 17,400
    floor, suggested, explanation = PricingService.calculate_deterministic_price(
        cost_floor=12000,
        logistics_cost=2500,
        min_margin_percent=0.20,
        market_reference_price=16000,
        strategy="cost_plus",
    )
    assert floor == 14500.0
    assert suggested >= floor
    assert suggested == 17400.0
    assert "Cost-Plus" in explanation


def test_negative_cost_raises_error():
    with pytest.raises(ValueError, match="cost_floor"):
        PricingService.calculate_deterministic_price(
            cost_floor=-5000,
            logistics_cost=1000,
            min_margin_percent=0.1,
            market_reference_price=15000,
        )


# -----------------------------------------------------------------------------
# Integration API Tests
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_market_observation_flow(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)
    headers = _make_token(str(manager.id))

    # 1. Ingest verified observation
    payload = {
        "source_id": "TEST_FEED_SOFRI",
        "source_name": "Viện Cây Ăn Quả Miền Nam (SOFRI)",
        "product": "pineapple",
        "variety": "MD2",
        "grade": "Grade A",
        "region": "ĐBSCL",
        "market_level": "farmgate",
        "price_min": 18500,
        "price_max": 21500,
        "price_typical": 20000,
        "currency": "VND",
        "unit": "kg",
        "published_at": datetime.now(timezone.utc).isoformat(),
        "is_test_fixture": True,
    }
    res = await client.post("/api/v1/pricing/observations", json=payload, headers=headers)
    assert res.status_code == 201
    data = res.json()
    assert data["source_id"] == "TEST_FEED_SOFRI"
    assert data["price_typical"] == 20000.0

    # 2. Query observations
    res_list = await client.get("/api/v1/pricing/observations?variety=MD2", headers=headers)
    assert res_list.status_code == 200
    assert len(res_list.json()) >= 1


@pytest.mark.asyncio
async def test_api_recommendation_and_approval_workflow(client: AsyncClient, db_session: AsyncSession):
    farm = await _create_farm(db_session)
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)
    farmer = await _create_user(db_session, role=UserRole.FARMER, farm_id=farm.id)
    mgr_headers = _make_token(str(manager.id))
    farmer_headers = _make_token(str(farmer.id))

    # Ingest a fresh observation first
    await client.post(
        "/api/v1/pricing/observations",
        json={
            "source_id": "HAU_GIANG_MARKET",
            "source_name": "Sở NN&PTNT Hậu Giang",
            "product": "pineapple",
            "variety": "MD2",
            "grade": "Grade A",
            "region": "Hậu Giang",
            "market_level": "farmgate",
            "price_min": 19000,
            "price_max": 23000,
            "price_typical": 21000,
            "currency": "VND",
            "unit": "kg",
            "published_at": datetime.now(timezone.utc).isoformat(),
            "is_test_fixture": True,
        },
        headers=mgr_headers,
    )

    # 1. Generate recommendation
    rec_payload = {
        "farm_id": str(farm.id),
        "variety": "MD2",
        "grade": "Grade A",
        "cost_floor": 13000,
        "logistics_cost": 2000,
        "min_margin_percent": 0.20,
        "strategy": "market_match",
        "quality_multiplier": 1.05,
    }
    res_rec = await client.post("/api/v1/pricing/recommendations", json=rec_payload, headers=mgr_headers)
    assert res_rec.status_code == 201
    rec_data = res_rec.json()
    rec_id = rec_data["id"]
    assert rec_data["floor_price"] == 15000.0
    assert rec_data["status"] == "pending"
    assert rec_data["suggested_price"] >= 15000.0

    # 2. Unauthorized approval attempt by regular farmer -> 403 Forbidden
    res_unauth = await client.post(
        f"/api/v1/pricing/recommendations/{rec_id}/approve",
        json={"notes": "Farmer trying to approve"},
        headers=farmer_headers,
    )
    assert res_unauth.status_code == 403

    # 3. Manager attempts approval below floor price -> 400 Bad Request
    res_below_floor = await client.post(
        f"/api/v1/pricing/recommendations/{rec_id}/approve",
        json={"approved_price": 10000.0, "notes": "Below floor"},
        headers=mgr_headers,
    )
    assert res_below_floor.status_code == 400
    err_body = res_below_floor.json()
    err_msg = err_body.get("message") or err_body.get("detail") or ""
    assert "không được thấp hơn giá sàn" in err_msg

    # 4. Manager approves recommendation with valid selling price
    res_approve = await client.post(
        f"/api/v1/pricing/recommendations/{rec_id}/approve",
        json={"approved_price": 22500.0, "notes": "Phê duyệt giá bán chính thức cho hợp đồng tuần 43"},
        headers=mgr_headers,
    )
    assert res_approve.status_code == 200
    approved_data = res_approve.json()
    assert approved_data["status"] == "approved"
    assert approved_data["approved_price"] == 22500.0
    assert len(approved_data["audits"]) >= 2  # created + approved

    # 5. Query active commercial selling price
    res_active = await client.get(
        f"/api/v1/pricing/active?farm_id={farm.id}&variety=MD2&grade=Grade A",
        headers=mgr_headers,
    )
    assert res_active.status_code == 200
    active_data = res_active.json()
    assert active_data["active_price"] == 22500.0
    assert active_data["source_recommendation_id"] == rec_id

    # 6. Test Rollback
    res_rollback = await client.post(
        f"/api/v1/pricing/recommendations/{rec_id}/rollback",
        json={"notes": "Thu hồi giá do thương lái hủy đơn hàng"},
        headers=mgr_headers,
    )
    assert res_rollback.status_code == 200
    assert res_rollback.json()["status"] == "rolled_back"


@pytest.mark.asyncio
async def test_tenant_isolation_pricing(client: AsyncClient, db_session: AsyncSession):
    farm_a = await _create_farm(db_session, name="Farm A")
    farm_b = await _create_farm(db_session, name="Farm B")

    manager_a = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm_a.id)
    headers_a = _make_token(str(manager_a.id))

    # Manager A tries to generate recommendation for Farm B -> 403 Forbidden
    res = await client.post(
        "/api/v1/pricing/recommendations",
        json={
            "farm_id": str(farm_b.id),
            "variety": "MD2",
            "grade": "Grade A",
            "cost_floor": 12000,
            "logistics_cost": 1000,
            "min_margin_percent": 0.15,
            "strategy": "cost_plus",
        },
        headers=headers_a,
    )
    assert res.status_code == 403
