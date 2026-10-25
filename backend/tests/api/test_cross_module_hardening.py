"""
Cross-Module Integration and Multi-Tenant Security Tests (Phases 3 & 4).
Executes Scenarios A, B, C, D, E, and F to prove end-to-end operational readiness.
"""

from datetime import datetime, timezone, timedelta
import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.models.batch import FarmBatch, BatchTimelineEvent
from app.models.alarm import Alarm, AlarmSeverity, AlarmStatus
from app.rag.ingestion.table_extractor import TableExtractor, DeterministicTableLookup
from app.services.speech_evaluator import VietnameseSpeechEvaluator
from app.services.notification_service import NotificationService
from app.services.report_service import ReportService
from app.schemas.report import ReportType
from app.services.pricing_service import PricingService
from app.schemas.pricing import PriceRecommendationCreate, PriceApprovalRequest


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
        username=f"cross_user_{uuid.uuid4().hex[:8]}",
        email=f"cross_{uuid.uuid4().hex[:8]}@test.com",
        hashed_password="$2b$12$fakehash",
        full_name="Kỹ Sư Trưởng Trang Trại",
        role=role,
        is_active=True,
        farm_id=farm_id,
    )
    db.add(user)
    await db.flush()
    return user


async def _create_farm(db: AsyncSession, name: str = "Trang Trại MD2 Cầu Đúc") -> Farm:
    farm = Farm(
        id=uuid.uuid4(),
        name=name,
        location="Vị Thanh, Hậu Giang",
        area_m2=25000.0,
        crop_type="pineapple",
    )
    db.add(farm)
    await db.flush()
    return farm


# -----------------------------------------------------------------------------
# Scenario A: IoT Alert -> Notification -> Report
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_a_iot_alert_to_notification_and_report(db_session: AsyncSession):
    farm = await _create_farm(db_session)
    user = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)

    # 1. IoT rule engine raises an alarm
    alarm = Alarm(
        id=uuid.uuid4(),
        farm_id=farm.id,
        alarm_type="low_soil_moisture",
        severity=AlarmSeverity.CRITICAL,
        status=AlarmStatus.ACTIVE,
        message="Độ ẩm đất lô 1 giảm sâu (32.4% < 45.0%). Nguy cơ héo rễ dứa MD2.",
        triggered_at=datetime.now(timezone.utc),
    )
    db_session.add(alarm)
    await db_session.flush()

    # 2. Notification Service dispatches alert
    notif_svc = NotificationService()
    notif, is_created = await notif_svc.dispatch_event(
        db=db_session,
        farm_id=farm.id,
        event_type="soil_moisture_critical",
        severity=AlarmSeverity.CRITICAL,
        title="[CẢNH BÁO KHẨN] Độ ẩm đất tụt giảm nghiêm trọng",
        message=alarm.message,
        event_id=f"alarm-{alarm.id}",
        recipient_id=user.id,
    )
    assert notif.id is not None
    assert is_created is True
    assert len(notif.deliveries) >= 2  # in_app + email

    # 3. Report Service queries farm data and exports R01 Environmental Report
    report_svc = ReportService()
    start_date = datetime.now(timezone.utc) - timedelta(days=7)
    end_date = datetime.now(timezone.utc) + timedelta(days=1)
    
    r01_data = await report_svc.get_report_data(
        db=db_session,
        farm=farm,
        report_type=ReportType.ENVIRONMENTAL_ANALYTICS,
        from_date=start_date,
        to_date=end_date,
    )
    assert r01_data.farm_name == farm.name
    assert r01_data.summary_kpis is not None


# -----------------------------------------------------------------------------
# Scenario B: Table RAG -> Structured Lookup
# -----------------------------------------------------------------------------

def test_scenario_b_table_rag_to_structured_lookup():
    md2_table_raw = """
| Giai đoạn sinh trưởng | N (Đạm kg/ha) | P2O5 (Lân kg/ha) | K2O (Kali kg/ha) |
| :--- | :--- | :--- | :--- |
| Cây con hồi xanh | 40 | 60 | 30 |
| Phát triển thân lá | 120 | 80 | 100 |
| Phân hóa mầm hoa | 60 | 40 | 180 |
| Nuôi quả non | 30 | 20 | 150 |
| Chín quả | 0 | 0 | 80 |
"""
    extractor = TableExtractor()
    tables = extractor.extract_tables_from_markdown(md2_table_raw, document_id="FAO_MD2_GUIDE")
    assert len(tables) == 1
    table = tables[0]

    # Deterministic Cell Lookup for Nitrogen in flower differentiation stage
    cell = DeterministicTableLookup.lookup_cell(
        table=table,
        row_query="Phân hóa mầm hoa",
        target_column="Đạm",
    )
    assert cell is not None
    assert cell["value"] == "60"


# -----------------------------------------------------------------------------
# Scenario C: Voice -> Evaluation & Intent/Entity Normalization
# -----------------------------------------------------------------------------

def test_scenario_c_voice_workflow_normalization():
    evaluator = VietnameseSpeechEvaluator()
    spoken_audio = "Cho tôi kiểm tra độ ẩm đất và nguy cơ nấm Fusarium trên dứa MD2 lô 3"
    reference = "cho tôi kiểm tra độ ẩm đất và nguy cơ nấm fusarium trên dứa md2 lô 3"

    norm_spoken = evaluator.normalize_vietnamese_text(spoken_audio)
    norm_ref = evaluator.normalize_vietnamese_text(reference)
    assert norm_spoken == norm_ref

    wer = evaluator.calculate_wer(reference, spoken_audio)
    cer = evaluator.calculate_cer(reference, spoken_audio)
    intent_match, entity_recall = evaluator.evaluate_intent_and_entities(
        expected_intent="query_sensor_and_disease",
        predicted_intent="query_sensor_and_disease",
        expected_entities=["fusarium", "dứa md2", "độ ẩm đất"],
        hypothesis=spoken_audio,
    )
    assert wer == 0.0
    assert cer == 0.0
    assert intent_match is True
    assert entity_recall == 1.0


# -----------------------------------------------------------------------------
# Scenario D: Market Price Recommendation -> Manager Approval Workflow
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_d_market_price_to_approved_selling_price(db_session: AsyncSession):
    farm = await _create_farm(db_session)
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)

    pricing_svc = PricingService(db_session)
    rec = await pricing_svc.generate_price_recommendation(
        user_id=manager.id,
        req=PriceRecommendationCreate(
            farm_id=farm.id,
            variety="MD2",
            grade="Grade A",
            cost_floor=13500.0,
            logistics_cost=1500.0,
            min_margin_percent=0.25,
            strategy="cost_plus",
        ),
    )
    assert rec.status == "pending"
    assert rec.floor_price == 15000.0
    assert rec.suggested_price >= 18750.0

    # Manager approves selling price
    approved = await pricing_svc.approve_recommendation(
        rec.id,
        manager,
        PriceApprovalRequest(approved_price=19000.0, notes="Hợp đồng tiêu thụ xuất khẩu Nhật Bản"),
    )
    assert approved.status == "approved"
    assert approved.approved_price == 19000.0

    # Verify active price query
    active = await pricing_svc.get_active_price(farm.id, "MD2", "Grade A")
    assert active is not None
    assert active.approved_price == 19000.0


# -----------------------------------------------------------------------------
# Scenario E: Traceability Lineage -> QR -> PDF Verification
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_e_traceability_to_pdf_report(db_session: AsyncSession):
    farm = await _create_farm(db_session)
    seed_dt = datetime.now(timezone.utc) - timedelta(days=450)
    harv_dt = datetime.now(timezone.utc) - timedelta(days=2)

    batch = FarmBatch(
        id=uuid.uuid4(),
        farm_id=farm.id,
        batch_code="MD2-E2E-2026-X1",
        name="Lô dứa MD2 VietGAP Long Mỹ",
        status="harvested",
        seed_date=seed_dt,
        harvest_date=harv_dt,
    )
    db_session.add(batch)
    await db_session.flush()

    event = BatchTimelineEvent(
        id=uuid.uuid4(),
        batch_id=batch.id,
        step_name="Thu hoạch quả",
        description="Thu hoạch dứa MD2 đạt độ brix 14.5%, đóng sọt xốp bảo vệ vỏ quả",
        event_date=harv_dt,
        is_completed=True,
        icon_type="check",
    )
    db_session.add(event)
    await db_session.flush()

    # Generate PDF Traceability Report
    report_svc = ReportService()
    data = await report_svc.get_report_data(
        db=db_session,
        farm=farm,
        report_type=ReportType.PRODUCT_TRACEABILITY,
        from_date=seed_dt,
        to_date=harv_dt,
        batch_id=batch.id,
    )
    assert data.rows[0][0] == "MD2-E2E-2026-X1"
    assert len(data.rows) >= 1

    pdf_bytes = report_svc.render_pdf(data)
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 20000


# -----------------------------------------------------------------------------
# Scenario F: Multi-Tenant Negative Security & Isolation Tests
# -----------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scenario_f_negative_security_tenant_isolation(client: AsyncClient, db_session: AsyncSession):
    farm_a = await _create_farm(db_session, name="Trang Trại Hậu Giang (Farm A)")
    farm_b = await _create_farm(db_session, name="Trang Trại Tiền Giang (Farm B)")

    user_a = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm_a.id)
    user_b = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm_b.id)
    headers_a = _make_token(str(user_a.id))

    # 1. User A tries to view Batches of Farm B -> 403 Forbidden
    res_batch = await client.get(f"/api/v1/batches/?farm_id={farm_b.id}", headers=headers_a)
    assert res_batch.status_code == 403

    # 2. User A tries to list Pricing Recommendations of Farm B -> 403 Forbidden
    res_pricing = await client.get(f"/api/v1/pricing/recommendations?farm_id={farm_b.id}", headers=headers_a)
    assert res_pricing.status_code == 403

    # 3. User A tries to export Environmental Report of Farm B -> 403 Forbidden
    res_report = await client.post(
        "/api/v1/reports/export",
        json={
            "farm_id": str(farm_b.id),
            "report_type": "ENVIRONMENTAL_ANALYTICS",
            "format": "PDF",
            "from_date": "2026-01-01T00:00:00Z",
            "to_date": "2026-10-25T00:00:00Z",
        },
        headers=headers_a,
    )
    assert res_report.status_code == 403
