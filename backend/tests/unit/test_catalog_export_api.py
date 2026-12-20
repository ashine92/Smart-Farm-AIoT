from io import BytesIO
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from openpyxl import load_workbook
from app.api.v1 import reports
from app.core.dependencies import get_current_user, get_db
from app.models.enums import UserRole


@pytest.fixture
async def catalog_export(monkeypatch):
    farm_id = uuid4()
    user = NS(id=uuid4(), role=UserRole.ADMIN)
    preview = dict(report_code='MT-01', report_name='Môi trường', farm_id=str(farm_id), farm_name='SIMULATED',
                   from_date='01/12/2026', to_date='19/12/2026', status='AVAILABLE',
                   summary_kpis={'Đếm': 0}, table_headers=['Thông số', 'Giá trị'],
                   table_rows=[{'Thông số': 'Mưa', 'Giá trị': 0}])
    definition = dict(category='ENVIRONMENT_IOT')
    monkeypatch.setattr(reports, 'require_farm_access', AsyncMock())
    monkeypatch.setattr(reports.catalog_service, 'get_report_definition', lambda code: definition if code == 'MT-01' else None)
    generator = AsyncMock(return_value=preview)
    monkeypatch.setattr(reports.catalog_service, 'generate_report_data', generator)
    app = FastAPI()
    app.include_router(reports.router)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: NS()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        yield NS(client=client, user=user, preview=preview, definition=definition, generator=generator,
                 payload=dict(farm_id=str(farm_id), report_code='MT-01', from_date='2026-12-01T00:00:00+07:00',
                              to_date='2026-12-19T23:59:59+07:00'))


@pytest.mark.asyncio
@pytest.mark.parametrize('format', ['PDF', 'EXCEL', 'CSV'])
async def test_export_uses_selected_catalog_and_preserves_zero(catalog_export, format):
    c = catalog_export
    response = await c.client.post('/reports/catalog/export', json={**c.payload, 'format': format})
    assert response.status_code == 200, response.text[:500] if format == 'CSV' else response.status_code
    assert c.generator.await_args.kwargs['report_code'] == 'MT-01'
    assert c.generator.await_args.kwargs['from_date'].day == 1
    assert 'MT-01.' in response.headers['content-disposition']
    if format == 'PDF': assert response.content.startswith(b'%PDF')
    elif format == 'CSV': assert 'Mưa,0' in response.content.decode('utf-8-sig')
    else:
        sheet = load_workbook(BytesIO(response.content)).active
        assert any(tuple(cell.value for cell in row[:2]) == ('Mưa', 0) for row in sheet)


@pytest.mark.asyncio
async def test_export_keeps_role_financial_farm_and_pending_checks(catalog_export):
    c = catalog_export
    c.user.role = UserRole.FARMER
    assert (await c.client.post('/reports/catalog/export', json={**c.payload, 'format': 'CSV'})).status_code == 403
    c.user.role = UserRole.AGRICULTURAL_EXPERT
    c.definition['category'] = 'FINANCIAL'
    assert (await c.client.post('/reports/catalog/export', json={**c.payload, 'format': 'CSV'})).status_code == 403
    c.user.role = UserRole.ADMIN
    c.preview['status'] = 'DATA_PENDING'
    assert (await c.client.post('/reports/catalog/export', json={**c.payload, 'format': 'CSV'})).status_code == 409
    assert (await c.client.post('/reports/catalog/export', json={**c.payload, 'format': 'CSV', 'report_code': 'MISSING'})).status_code == 404
