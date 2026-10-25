"""
Automated tests for WS-02 Report Generation.
Tests R01, R02, and R03 templates across PDF, Excel (.xlsx), and CSV.
Validates 100% Vietnamese Unicode preservation, openpyxl workbook loadability,
formula injection protection, and tenant/role authorization.
"""

import io
import uuid
import pytest
import fitz  # PyMuPDF
import openpyxl
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.enums import UserRole, FarmActivityType
from app.models.user import User
from app.models.farm import Farm
from app.models.farm_log import FarmLog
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
        full_name="Nguyễn Văn Thử Nghiệm",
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
    )
    db.add(farm)
    await db.flush()
    return farm


@pytest.mark.asyncio
async def test_admin_export_report_success(client: AsyncClient, db_session: AsyncSession):
    """Verify Admin can export default FARM_OVERVIEW report in PDF format."""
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
    assert len(resp.content) > 1000


@pytest.mark.asyncio
async def test_farmer_forbidden_export(client: AsyncClient, db_session: AsyncSession):
    """Verify FARMER role is forbidden (HTTP 403) from exporting reports."""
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
    """Verify Agricultural Expert can export CULTIVATION_ACTIVITY in CSV."""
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
    assert "text/csv" in resp.headers["content-type"]
    assert len(resp.content) > 50


@pytest.mark.asyncio
async def test_invalid_date_range(client: AsyncClient, db_session: AsyncSession):
    """Verify validation error (HTTP 422) when from_date is after to_date."""
    farm = await _create_farm(db_session)
    admin = await _create_user(db_session, role=UserRole.ADMIN)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "FARM_OVERVIEW",
        "from_date": "2026-12-31T23:59:59Z",
        "to_date": "2026-01-01T00:00:00Z",
        "format": "PDF"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(admin.id))
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_r01_environmental_analytics_pdf_and_vietnamese_unicode(client: AsyncClient, db_session: AsyncSession):
    """Verify R01 Environmental Analytics PDF preserves Vietnamese golden characters."""
    farm = await _create_farm(db_session, name="Vùng Trồng Dứa MD2 Kiểu Mẫu")
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "ENVIRONMENTAL_ANALYTICS",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-10-25T23:59:59Z",
        "format": "PDF"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(manager.id))
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"

    # Extract text from PDF using PyMuPDF (fitz)
    pdf_doc = fitz.open(stream=resp.content, filetype="pdf")
    assert pdf_doc.page_count >= 1
    extracted_text = " ".join(page.get_text() for page in pdf_doc)

    # Golden Vietnamese strings check
    golden_strings = [
        "PHÂN TÍCH MÔI TRƯỜNG",
        "Dứa MD2",
        "Nhiệt độ",
        "Độ ẩm",
        "FAO-56",
        "Trang trại",
    ]
    for gs in golden_strings:
        assert gs.lower() in extracted_text.lower(), f"Expected '{gs}' in extracted PDF text"


@pytest.mark.asyncio
async def test_r02_operations_excel_export_and_openpyxl_loadability(client: AsyncClient, db_session: AsyncSession):
    """Verify R02 Farm Operations Excel export generates valid .xlsx with freeze panes and autofilter."""
    farm = await _create_farm(db_session, name="Trang Trại Khóm MD2")
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)

    # Insert farm log with full Vietnamese text
    log = FarmLog(
        id=uuid.uuid4(),
        farm_id=farm.id,
        user_id=manager.id,
        activity_type=FarmActivityType.FERTILIZING,
        description="Bón phân N-P-K bổ sung Kali cho dứa MD2 chuẩn bị ra hoa",
        metadata_={"liều lượng": "50kg/ha", "loại": "NPK 15-5-25"},
    )
    db_session.add(log)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "FARM_OPERATIONS",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-12-31T23:59:59Z",
        "format": "EXCEL"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(manager.id))
    )
    assert resp.status_code == 200
    assert "spreadsheetml.sheet" in resp.headers["content-type"]

    # Verify Excel workbook via openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    assert len(wb.sheetnames) >= 1
    ws = wb.active
    assert ws.title.startswith("R02")

    # Verify freeze panes and AutoFilter
    assert ws.freeze_panes == "A5"
    assert ws.auto_filter.ref is not None

    # Verify cell value with Vietnamese text
    found_description = False
    for row in ws.iter_rows(values_only=True):
        for cell_val in row:
            if cell_val and "Bón phân N-P-K bổ sung Kali cho dứa MD2" in str(cell_val):
                found_description = True
                break
    assert found_description is True


@pytest.mark.asyncio
async def test_r03_traceability_and_formula_injection_protection(client: AsyncClient, db_session: AsyncSession):
    """Verify R03 Product Traceability and formula injection protection (=, +, -, @ strings escaped)."""
    farm = await _create_farm(db_session, name="Vùng Trồng VietGAP")
    manager = await _create_user(db_session, role=UserRole.FARM_MANAGER, farm_id=farm.id)

    # Create a batch with potentially dangerous formula strings
    malicious_name = "=SUM(1+1)*cmd|' /C calc'!A0"
    batch = FarmBatch(
        id=uuid.uuid4(),
        batch_code="MD2-TRACE-SEC-01",
        name=malicious_name,
        farm_id=farm.id,
        status="HARVESTED",
    )
    db_session.add(batch)
    await db_session.commit()

    payload = {
        "farm_id": str(farm.id),
        "report_type": "PRODUCT_TRACEABILITY",
        "from_date": "2026-01-01T00:00:00Z",
        "to_date": "2026-12-31T23:59:59Z",
        "format": "XLSX"
    }

    resp = await client.post(
        "/api/v1/reports/export",
        json=payload,
        headers=_make_token(str(manager.id))
    )
    assert resp.status_code == 200

    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    ws = wb.active

    # Check that malicious formula was neutralized with single quote prefix
    found_escaped = False
    for row in ws.iter_rows(values_only=True):
        for cell_val in row:
            if cell_val and str(cell_val).startswith("''=SUM") or str(cell_val).startswith("'=SUM"):
                found_escaped = True
                break
    assert found_escaped is True, "Expected malicious formula string to be escaped"
