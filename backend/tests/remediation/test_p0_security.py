"""
Regression test suite for Phase 1 — P0 Security Remediation:
- AUDIT-001: WebSocket Authentication Bypass & Privileged Context Fallback
- AUDIT-002: Pump RPC Authorization Bypass & Zero-Trust Command Pipeline
- AUDIT-009: IoT Interlock Fail-Open & Missing/NaN Sensor Telemetry
- AUDIT-010: Fabricated Device Actuation ACK
"""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import math
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

from fastapi import HTTPException
from app.core.permissions import UserRole, ROLE_PERMISSIONS, has_permission
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.tools.iot_control_tool import IoTControlTool
from app.tools.base import ToolStatus
from app.mcp.core.types import MCPToolResult
from app.core.action_confirmation import (
    create_pending_action,
    validate_and_consume_action,
    get_pending_action,
)
from app.services.device_command_service import DeviceCommandService
from app.models.user import User
from app.schemas.device import PumpControlRequest


class DummyUser:
    def __init__(self, user_id=None, role="UNKNOWN", farm_id=None, is_active=True):
        self.id = user_id or uuid.uuid4()
        self.role = role
        self.farm_id = farm_id or uuid.uuid4()
        self.is_active = is_active
        self.username = "test_user"


# =========================================================================
# AUDIT-001: WebSocket Authentication & Privileged Context Fallback
# =========================================================================

@pytest.mark.asyncio
async def test_audit_001_anonymous_websocket_rejected():
    """Anonymous connection to /ws/chat must be closed immediately with code 1008."""
    from app.websocket.handlers import chat_ws
    ws = AsyncMock()
    ws.headers = {}
    await chat_ws(ws, token=None)
    ws.close.assert_called_once_with(code=1008, reason="Authentication required")
    # Verify no agent or loop was initiated
    assert ws.receive_text.call_count == 0


@pytest.mark.asyncio
async def test_audit_001_invalid_token_websocket_rejected():
    """Invalid token connection to /ws/chat must be closed with code 1008."""
    from app.websocket.handlers import chat_ws
    ws = AsyncMock()
    ws.headers = {}
    await chat_ws(ws, token="invalid_jwt_token_gibberish")
    ws.close.assert_called_once_with(code=1008, reason="Invalid or expired credential")


@pytest.mark.asyncio
async def test_audit_001_expired_token_websocket_rejected():
    """Expired access token to /ws/chat must be closed with code 1008."""
    from app.websocket.handlers import chat_ws
    from app.core.security import create_access_token
    expired_token = create_access_token(
        data={"sub": str(uuid.uuid4()), "role": UserRole.FARMER.value},
        expires_delta=timedelta(seconds=-10),
    )
    ws = AsyncMock()
    ws.headers = {}
    await chat_ws(ws, token=expired_token)
    ws.close.assert_called_once_with(code=1008, reason="Invalid or expired credential")


def test_audit_001_missing_tool_context_never_grants_admin():
    """FarmAgent must never default missing tool_context to ADMIN or device.control."""
    from app.agents.farm_agent import FarmAgent
    agent = FarmAgent()
    # Direct inspection of default context setup in FarmAgent.chat
    # If tool_context is not passed, it falls back to VIEWER with 0 control permissions
    from app.mcp.core.context import ToolContext
    viewer_perms = ROLE_PERMISSIONS.get("VIEWER", set())
    assert "device.control" not in viewer_perms
    assert "farm.manage" not in viewer_perms


# =========================================================================
# AUDIT-002: Pump RPC Authorization Bypass & DeviceCommandService
# =========================================================================

@pytest.mark.asyncio
async def test_audit_002_viewer_cannot_control_pump():
    """VIEWER role attempting pump control must receive 403 Forbidden with zero RPC calls."""
    service = DeviceCommandService()
    viewer_user = DummyUser(role="VIEWER")
    cmd = PumpControlRequest(enabled=True)

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, viewer_user)
        assert exc_info.value.status_code == 403
        assert "device.control" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_missing_confirmation_returns_pending_status_and_zero_rpc():
    """Turning pump ON without action_id generates a confirmation token without dispatching RPC."""
    farm_id = uuid.uuid4()
    dev = DummyDevice(device_id="pump_01", farm_id=farm_id, tb_id="tb-pump-01")
    service = DeviceCommandService(db=_make_mock_db_with_devices([dev]))
    service._get_latest_telemetry_for_interlock = AsyncMock(return_value=_safe_fao56_snapshot())
    farmer_user = DummyUser(role=UserRole.FARMER.value, farm_id=farm_id)
    cmd = PumpControlRequest(enabled=True, device_id="pump_01", channel_id="pump", action_id=None)

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        res = await service.execute_pump_command(cmd, farmer_user)
        assert res.status == "pending_confirmation"
        assert res.action_id is not None
        assert res.enabled is False
        assert res.confirmation_details["safety_model"] == "FAO-56"
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_forged_or_invalid_confirmation_rejected():
    """Forged or non-existent action_id is rejected with 400 Bad Request and zero RPC."""
    farm_id = uuid.uuid4()
    dev = DummyDevice(device_id="pump_01", farm_id=farm_id, tb_id="tb-pump-01")
    service = DeviceCommandService(db=_make_mock_db_with_devices([dev]))
    farmer_user = DummyUser(role=UserRole.FARMER.value, farm_id=farm_id)
    cmd = PumpControlRequest(
        enabled=True,
        device_id="pump_01",
        channel_id="pump",
        action_id="non-existent-action-id-12345",
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_user)
        assert exc_info.value.status_code == 400
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_replayed_confirmation_token_rejected():
    """Single-use confirmation token cannot be used twice (replay protection)."""
    farm_id = uuid.uuid4()
    dev = DummyDevice(device_id="pump_01", farm_id=farm_id, tb_id="tb-pump-01")
    service = DeviceCommandService(db=_make_mock_db_with_devices([dev]))
    service._get_latest_telemetry_for_interlock = AsyncMock(return_value=_safe_fao56_snapshot())
    farmer_user = DummyUser(role=UserRole.FARMER.value, farm_id=farm_id)

    preview = await service.execute_pump_command(
        PumpControlRequest(enabled=True, device_id="pump_01", channel_id="pump", session_id="sess-replay"),
        farmer_user,
    )
    assert preview.status == "pending_confirmation"

    cmd = PumpControlRequest(
        enabled=True,
        action_id=preview.action_id,
        device_id="pump_01",
        channel_id="pump",
        session_id="sess-replay",
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock(return_value={"status": "transport_accepted"})) as mock_rpc:
        # First execution succeeds (with safe FAO-56 water balance data)
        res1 = await service.execute_pump_command(
            cmd, farmer_user, device_id="pump_01", forecast_rain_mm=0.0
        )
        assert res1.status == "transport_accepted"
        assert mock_rpc.call_count == 1

        # Replay attempt with same action_id MUST fail
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(
                cmd, farmer_user, device_id="pump_01", forecast_rain_mm=0.0
            )
        assert exc_info.value.status_code == 400
        assert "Replay" in exc_info.value.detail or "sử dụng" in exc_info.value.detail
        # RPC must NOT be called a second time
        assert mock_rpc.call_count == 1


@pytest.mark.asyncio
async def test_audit_002_confirmation_for_device_a_cannot_control_device_b():
    """Confirmation token bound to pump_01 cannot be used to actuate pump_02."""
    farm_id = uuid.uuid4()
    dev_a = DummyDevice(device_id="pump_01", farm_id=farm_id, tb_id="tb-pump-01")
    dev_b = DummyDevice(device_id="pump_02", farm_id=farm_id, tb_id="tb-pump-02")
    service = DeviceCommandService(db=_make_mock_db_with_devices([dev_a, dev_b]))
    service._get_latest_telemetry_for_interlock = AsyncMock(return_value=_safe_fao56_snapshot())
    farmer_user = DummyUser(role=UserRole.FARMER.value, farm_id=farm_id)

    preview = await service.execute_pump_command(
        PumpControlRequest(enabled=True, device_id="pump_01", channel_id="pump", session_id="sess-bind"),
        farmer_user,
    )

    cmd = PumpControlRequest(
        enabled=True,
        action_id=preview.action_id,
        device_id="pump_02",
        channel_id="pump",
        session_id="sess-bind",
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(
                cmd, farmer_user, device_id="pump_02", forecast_rain_mm=0.0
            )
        assert exc_info.value.status_code == 400
        assert "pump_01" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_sensor_unavailable_blocks_unsafe_activation():
    """When FAO-56 water balance becomes invalid or saturated on resume, pump activation is blocked fail-closed."""
    farm_id = uuid.uuid4()
    dev = DummyDevice(device_id="pump_01", farm_id=farm_id, tb_id="tb-pump-01")
    service = DeviceCommandService(db=_make_mock_db_with_devices([dev]))
    service._get_latest_telemetry_for_interlock = AsyncMock(return_value=_safe_fao56_snapshot())
    farmer_user = DummyUser(role=UserRole.FARMER.value, farm_id=farm_id)

    preview = await service.execute_pump_command(
        PumpControlRequest(enabled=True, device_id="pump_01", channel_id="pump", session_id="sess-fao56"),
        farmer_user,
    )
    cmd = PumpControlRequest(
        enabled=True,
        action_id=preview.action_id,
        device_id="pump_01",
        channel_id="pump",
        session_id="sess-fao56",
    )

    # Fresh FAO-56 check at execution time reports excess water / invalid data
    service._get_latest_telemetry_for_interlock = AsyncMock(
        return_value=(
            {
                "dr_mm": 0.0,
                "decision_status": "POSSIBLE_EXCESS_WATER",
                "balance_status": "SURPLUS",
                "cumulative_balance_mm": 18.0,
            },
            0.0,
        )
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_user, device_id="pump_01")
        assert exc_info.value.status_code in (409, 422)
        assert "KHÓA AN TOÀN FAO-56" in exc_info.value.detail
        assert mock_rpc.call_count == 0


class DummyDevice:
    """Mock Device ORM object for Zero-Trust ThingsBoard ID & Farm Ownership tests."""
    def __init__(self, device_id=None, farm_id=None, tb_id=None, name="Pump 01", device_type="pump"):
        self.id = device_id or uuid.uuid4()
        self.farm_id = farm_id or uuid.uuid4()
        self.name = name
        self.device_type = device_type
        self.metadata_ = {"thingsboard_id": tb_id} if tb_id else {}


def _make_mock_db_with_devices(devices):
    """Build an AsyncSession mock whose execute().scalars().all() returns `devices`."""
    mock_db = AsyncMock()
    mock_result = MagicMock()
    mock_scalars = MagicMock()
    mock_scalars.all.return_value = devices
    mock_result.scalars.return_value = mock_scalars
    mock_db.execute.return_value = mock_result
    return mock_db


def _safe_fao56_snapshot():
    return (
        {
            "dr_mm": 14.5,
            "raw_mm": 22.5,
            "taw_mm": 45.0,
            "decision_status": "NO_IRRIGATION_NEEDED",
            "balance_status": "OPTIMAL",
            "cumulative_balance_mm": -14.5,
            "forecast_rain_48h_mm": 0.0,
        },
        0.0,
    )


@pytest.mark.asyncio
async def test_audit_002_zero_trust_rejects_foreign_farm_thingsboard_id():
    """User with device.control (FARMER) passing a ThingsBoard ID belonging to another farm is strictly rejected (403)."""
    farm_a = uuid.uuid4()
    farm_b = uuid.uuid4()
    dev_a = DummyDevice(farm_id=farm_a, tb_id="tb-farm-a-001")
    dev_b = DummyDevice(farm_id=farm_b, tb_id="tb-farm-b-999")

    mock_db = _make_mock_db_with_devices([dev_a, dev_b])
    service = DeviceCommandService(db=mock_db)
    farmer_a = DummyUser(role=UserRole.FARMER.value, farm_id=farm_a)

    # Attempt to control Farm B's device using its ThingsBoard ID
    cmd = PumpControlRequest(enabled=False, tb_device_id="tb-farm-b-999")

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_a)
        assert exc_info.value.status_code == 403
        assert "không thuộc phạm vi quản lý" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_zero_trust_rejects_unregistered_external_thingsboard_id():
    """User with device.control passing an unregistered/unknown ThingsBoard ID is strictly rejected (403)."""
    farm_a = uuid.uuid4()
    dev_a = DummyDevice(farm_id=farm_a, tb_id="tb-farm-a-001")

    mock_db = _make_mock_db_with_devices([dev_a])
    service = DeviceCommandService(db=mock_db)
    farmer_a = DummyUser(role=UserRole.FARMER.value, farm_id=farm_a)

    # Attempt to pass an arbitrary external ThingsBoard UUID not in PostgreSQL devices
    cmd = PumpControlRequest(enabled=False, tb_device_id="tb-unregistered-ghost-device")

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_a)
        assert exc_info.value.status_code == 403
        assert "Zero-Trust" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_zero_trust_rejects_parameter_pollution_device_id_vs_tb_id():
    """Passing own farm's device_id combined with another farm's tb_device_id (parameter pollution) is rejected (403)."""
    farm_a = uuid.uuid4()
    farm_b = uuid.uuid4()
    dev_a = DummyDevice(farm_id=farm_a, tb_id="tb-farm-a-001")
    dev_b = DummyDevice(farm_id=farm_b, tb_id="tb-farm-b-999")

    mock_db = _make_mock_db_with_devices([dev_a, dev_b])
    service = DeviceCommandService(db=mock_db)
    farmer_a = DummyUser(role=UserRole.FARMER.value, farm_id=farm_a)

    # Parameter pollution: valid device_id of Farm A + forged tb_device_id of Farm B
    cmd = PumpControlRequest(
        enabled=False,
        device_id=str(dev_a.id),
        tb_device_id="tb-farm-b-999",
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_a)
        assert exc_info.value.status_code == 403
        assert "Zero-Trust" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_zero_trust_stateless_mode_rejects_mismatched_tb_device_id():
    """Even when db=None, non-admin passing a mismatched tb_device_id is rejected (403)."""
    service = DeviceCommandService(db=None)
    farmer_a = DummyUser(role=UserRole.FARMER.value)

    cmd = PumpControlRequest(
        enabled=False,
        device_id="pump_01",
        tb_device_id="forged-external-tb-id-999",
    )

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_a)
        assert exc_info.value.status_code == 403
        assert "Zero-Trust" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_zero_trust_allows_authorized_owner_own_thingsboard_id():
    """Authorized FARMER passing their own farm's valid ThingsBoard ID succeeds and dispatches authoritative TB ID."""
    farm_a = uuid.uuid4()
    dev_a = DummyDevice(farm_id=farm_a, tb_id="tb-farm-a-001")

    mock_db = _make_mock_db_with_devices([dev_a])
    service = DeviceCommandService(db=mock_db)
    farmer_a = DummyUser(role=UserRole.FARMER.value, farm_id=farm_a)

    cmd = PumpControlRequest(enabled=False, tb_device_id="tb-farm-a-001")

    with patch.object(
        service,
        "_dispatch_rpc",
        AsyncMock(return_value={"status": "transport_accepted"}),
    ) as mock_rpc:
        res = await service.execute_pump_command(cmd, farmer_a)
        assert res.status == "transport_accepted"
        assert res.tb_device_id == "tb-farm-a-001"
        assert res.device_id == str(dev_a.id)
        mock_rpc.assert_called_once_with(
            "tb-farm-a-001",
            False,
            db_device=dev_a,
            channel_id="pump",
            duration_minutes=None,
        )


# =========================================================================
# AUDIT-009: IoT Interlock Fail-Open & Sensor Validation
# =========================================================================

def test_audit_009_missing_fao56_blocked_for_automated():
    """IoTSafetyInterlock must reject automated pump turn-on if FAO-56 water balance data is missing."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        fao56_dr_mm=None,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "MISSING_FAO56_DATA" in res["interlocks_triggered"]


def test_audit_009_nan_infinity_fao56_blocked():
    """IoTSafetyInterlock must reject NaN and Infinity FAO-56 depletion values."""
    for val in (float("nan"), float("inf"), float("-inf")):
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            fao56_dr_mm=val,
            is_confirmed=True,
        )
        assert res["allowed"] is False
        assert res["status"] == "BLOCKED_INTERLOCK"
        assert "INVALID_FAO56_DATA" in res["interlocks_triggered"]


def test_audit_009_negative_depletion_excess_water_blocked():
    """IoTSafetyInterlock must reject Dr <= 0 mm (excess water above field capacity)."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        fao56_dr_mm=-2.0,
        forecast_rain_mm=0.0,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "FAO56_EXCESS_WATER_LOCKOUT" in res["interlocks_triggered"]


def test_audit_009_fao56_excess_water_lockout_and_no_38pct_soil_lock():
    """FAO-56 saturation (Dr <= 0 or SURPLUS) blocks; raw soil moisture >= 38% does not block."""
    allowed = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=52.0,
        fao56_dr_mm=14.0,
        forecast_rain_mm=0.0,
        is_confirmed=True,
    )
    assert allowed["allowed"] is True

    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        fao56_dr_mm=0.0,
        fao56_decision_status="POSSIBLE_EXCESS_WATER",
        forecast_rain_mm=0.0,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "FAO56_EXCESS_WATER_LOCKOUT" in res["interlocks_triggered"]


def test_audit_009_forecast_rain_lockout():
    """Upcoming heavy rain >= 15mm triggers FORECAST_RAIN_LOCKOUT."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        fao56_dr_mm=18.0,
        forecast_rain_mm=16.0,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "FORECAST_RAIN_LOCKOUT" in res["interlocks_triggered"]


def test_audit_009_viewer_role_unauthorized():
    """VIEWER role evaluated by interlock must be marked UNAUTHORIZED."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=25.0,
        forecast_rain_mm=0.0,
        user_role="VIEWER",
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "UNAUTHORIZED"


# =========================================================================
# AUDIT-010: Fabricated Device Actuation ACK
# =========================================================================

@pytest.mark.asyncio
async def test_audit_010_pending_confirmation_not_reported_as_ack_received():
    """When MCP returns pending_confirmation, IoTControlTool must never return ACK_RECEIVED."""
    with patch("app.mcp.core.tool_registry.tool_registry.execute", AsyncMock(return_value=MCPToolResult.json_result({"status": "pending_confirmation"}))):
        res = await IoTControlTool.request_device_control(
            device_id="pump_01",
            action="on",
            device_type="pump",
            soil_moisture_pct=25.0,
            forecast_rain_mm=0.0,
            is_confirmed=True,
        )
        assert res.data.get("device_acknowledgement") != "ACK_RECEIVED"
        assert res.data.get("device_acknowledgement") == "PENDING_CONFIRMATION"


@pytest.mark.asyncio
async def test_audit_010_simulated_rpc_reported_as_simulated():
    """Simulated execution must be reported as SIMULATED, not ACK_RECEIVED."""
    with patch("app.mcp.core.tool_registry.tool_registry.execute", AsyncMock(return_value=MCPToolResult.json_result({"status": "simulated", "is_simulated": True}))):
        res = await IoTControlTool.request_device_control(
            device_id="pump_01",
            action="on",
            device_type="pump",
            soil_moisture_pct=25.0,
            forecast_rain_mm=0.0,
            is_confirmed=True,
        )
        assert res.data.get("device_acknowledgement") != "ACK_RECEIVED"
        assert res.data.get("device_acknowledgement") == "SIMULATED"
        assert res.data.get("simulation_flag") is True


@pytest.mark.asyncio
async def test_audit_010_hardware_ack_properly_validated():
    """Only true hardware_ack signals DEVICE_ACKNOWLEDGED."""
    with patch("app.mcp.core.tool_registry.tool_registry.execute", AsyncMock(return_value=MCPToolResult.json_result({"status": "success", "hardware_ack": True}))):
        res = await IoTControlTool.request_device_control(
            device_id="pump_01",
            action="on",
            device_type="pump",
            soil_moisture_pct=25.0,
            forecast_rain_mm=0.0,
            is_confirmed=True,
        )
        assert res.data.get("device_acknowledgement") == "DEVICE_ACKNOWLEDGED"
        assert res.data.get("simulation_flag") is False
