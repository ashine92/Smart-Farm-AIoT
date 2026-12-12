"""Manual operation permits missing agronomy, but cannot bypass known hazards."""
from types import SimpleNamespace as NS
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult
from app.core.evaluation_budget import BudgetLedger
from app.agents.operational_requests import explicit_location_name


def test_manual_missing_data_and_automatic_fail_closed():
    args=dict(device_id='simulator',device_type='pump',action='on',user_role='ADMIN',is_confirmed=True)
    assert not IoTSafetyInterlock.evaluate_control_request(**args)['allowed']
    manual=IoTSafetyInterlock.evaluate_control_request(**args,manual_request=True)
    assert manual['allowed'] and len(manual['warnings'])==2
    for moisture in (90,-1,float('nan')):
        assert not IoTSafetyInterlock.evaluate_control_request(**args,manual_request=True,soil_moisture_pct=moisture,forecast_rain_mm=0)['allowed']
    assert not IoTSafetyInterlock.evaluate_control_request(**{**args,'is_confirmed':False},manual_request=True)['allowed']


def test_gps_reason_is_not_address():
    assert explicit_location_name('Cập nhật GPS trang trại thành vĩ độ 10.8231, kinh độ 106.6297, lý do “Kiểm thử GPS”.') is None
    assert explicit_location_name('địa chỉ mới là “Khu B”, lý do “Kiểm thử GPS”')=='Khu B'


@pytest.mark.asyncio
async def test_business_cap_only_explicit_evaluation_preserves_existing_ledger(monkeypatch,tmp_path):
    settings=NS(evaluation_budget_enabled=True,ragas_ledger_path=tmp_path/'ledger.db')
    monkeypatch.setattr('app.core.config.get_settings',lambda:settings)
    registry=ToolRegistry()
    registry._execute_with_logging=AsyncMock(return_value=MCPToolResult.json_result({'ok':True}))
    ctx=ToolExecutionContext(user_id=uuid4(),user_role='ADMIN',permissions=set(),conversation_id='normal')
    token=current_tool_context.set(ctx)
    try:
        for _ in range(7):
            assert not (await registry.execute('check.test',{})).isError
        ledger=BudgetLedger(settings.ragas_ledger_path)
        for _ in range(5):ledger.consume_business_tool('evaluation-case')
        ctx._evaluation_case_key='evaluation-case'
        assert (await registry.execute('check.test',{})).isError
        assert registry._execute_with_logging.await_count==7
    finally:current_tool_context.reset(token)
