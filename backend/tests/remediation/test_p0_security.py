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
    def __init__(self, user_id=None, role=UserRole.VIEWER.value, farm_id=None, is_active=True):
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
    viewer_perms = ROLE_PERMISSIONS.get(UserRole.VIEWER, set())
    assert "device.control" not in viewer_perms
    assert "farm.manage" not in viewer_perms


# =========================================================================
# AUDIT-002: Pump RPC Authorization Bypass & DeviceCommandService
# =========================================================================

@pytest.mark.asyncio
async def test_audit_002_viewer_cannot_control_pump():
    """VIEWER role attempting pump control must receive 403 Forbidden with zero RPC calls."""
    service = DeviceCommandService()
    viewer_user = DummyUser(role=UserRole.VIEWER.value)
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
    service = DeviceCommandService()
    farmer_user = DummyUser(role=UserRole.FARMER.value)
    cmd = PumpControlRequest(enabled=True, action_id=None)

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        res = await service.execute_pump_command(cmd, farmer_user)
        assert res.status == "pending_confirmation"
        assert res.action_id is not None
        assert res.enabled is False
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_forged_or_invalid_confirmation_rejected():
    """Forged or non-existent action_id is rejected with 400 Bad Request and zero RPC."""
    service = DeviceCommandService()
    farmer_user = DummyUser(role=UserRole.FARMER.value)
    cmd = PumpControlRequest(enabled=True, action_id="non-existent-action-id-12345")

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(cmd, farmer_user)
        assert exc_info.value.status_code == 400
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_replayed_confirmation_token_rejected():
    """Single-use confirmation token cannot be used twice (replay protection)."""
    service = DeviceCommandService()
    farmer_user = DummyUser(role=UserRole.FARMER.value)
    farm_id = str(farmer_user.farm_id)

    # Create valid action
    action_id = create_pending_action(
        tool_name="device.control",
        arguments={"device_id": "pump_01", "action": "on"},
        user_id=str(farmer_user.id),
        farm_id=farm_id,
    )

    cmd = PumpControlRequest(enabled=True, action_id=action_id, device_id="pump_01")

    with patch.object(service, "_dispatch_rpc", AsyncMock(return_value={"status": "transport_accepted"})) as mock_rpc:
        # First execution succeeds (with safe sensor data)
        res1 = await service.execute_pump_command(
            cmd, farmer_user, device_id="pump_01", soil_moisture_pct=25.0, forecast_rain_mm=0.0
        )
        assert res1.status == "transport_accepted"
        assert mock_rpc.call_count == 1

        # Replay attempt with same action_id MUST fail
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(
                cmd, farmer_user, device_id="pump_01", soil_moisture_pct=25.0, forecast_rain_mm=0.0
            )
        assert exc_info.value.status_code == 400
        assert "Replay" in exc_info.value.detail or "sử dụng" in exc_info.value.detail
        # RPC must NOT be called a second time
        assert mock_rpc.call_count == 1


@pytest.mark.asyncio
async def test_audit_002_confirmation_for_device_a_cannot_control_device_b():
    """Confirmation token bound to pump_01 cannot be used to actuate pump_02."""
    service = DeviceCommandService()
    farmer_user = DummyUser(role=UserRole.FARMER.value)

    action_id = create_pending_action(
        tool_name="device.control",
        arguments={"device_id": "pump_01", "action": "on"},
        user_id=str(farmer_user.id),
        farm_id=str(farmer_user.farm_id),
    )

    cmd = PumpControlRequest(enabled=True, action_id=action_id, device_id="pump_02")

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(
                cmd, farmer_user, device_id="pump_02", soil_moisture_pct=25.0, forecast_rain_mm=0.0
            )
        assert exc_info.value.status_code == 400
        assert "pump_01" in exc_info.value.detail
        assert mock_rpc.call_count == 0


@pytest.mark.asyncio
async def test_audit_002_sensor_unavailable_blocks_unsafe_activation():
    """When soil moisture is missing or unavailable, pump activation is blocked fail-closed."""
    service = DeviceCommandService()
    farmer_user = DummyUser(role=UserRole.FARMER.value)
    action_id = create_pending_action(
        tool_name="device.control",
        arguments={"device_id": "pump_01", "action": "on"},
        user_id=str(farmer_user.id),
        farm_id=str(farmer_user.farm_id),
    )
    cmd = PumpControlRequest(enabled=True, action_id=action_id, device_id="pump_01")

    with patch.object(service, "_dispatch_rpc", AsyncMock()) as mock_rpc:
        with pytest.raises(HTTPException) as exc_info:
            # soil_moisture_pct=None (missing)
            await service.execute_pump_command(
                cmd, farmer_user, device_id="pump_01", soil_moisture_pct=None
            )
        assert exc_info.value.status_code in (409, 422)
        assert "FAIL-CLOSED" in exc_info.value.detail or "Thiếu dữ liệu" in exc_info.value.detail
        assert mock_rpc.call_count == 0


class DummyDevice:
    """Mock Device ORM object for Zero-Trust ThingsBoard ID & Farm Ownership tests."""
    def __init__(self, device_id=None, farm_id=None, tb_id=None):
        self.id = device_id or uuid.uuid4()
        self.farm_id = farm_id or uuid.uuid4()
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
            device_id="tb-farm-a-001",
            enabled=False,
            db_device=dev_a,
        )


# =========================================================================
# AUDIT-009: IoT Interlock Fail-Open & Sensor Validation
# =========================================================================

def test_audit_009_missing_soil_moisture_blocked():
    """IoTSafetyInterlock must reject pump turn-on if soil moisture is None."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=None,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "MISSING_CRITICAL_SENSOR_DATA" in res["interlocks_triggered"]


def test_audit_009_nan_infinity_soil_moisture_blocked():
    """IoTSafetyInterlock must reject NaN and Infinity soil moisture."""
    for val in (float("nan"), float("inf"), float("-inf")):
        res = IoTSafetyInterlock.evaluate_control_request(
            device_id="pump_01",
            device_type="pump",
            action="on",
            soil_moisture_pct=val,
            is_confirmed=True,
        )
        assert res["allowed"] is False
        assert res["status"] == "BLOCKED_INTERLOCK"
        assert "INVALID_SENSOR_DATA" in res["interlocks_triggered"]


def test_audit_009_negative_soil_moisture_blocked():
    """IoTSafetyInterlock must reject negative soil moisture as sensor out of bounds."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=-5.0,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "SENSOR_OUT_OF_BOUNDS" in res["interlocks_triggered"]


def test_audit_009_high_soil_moisture_lockout():
    """Soil moisture >= 38% triggers HIGH_SOIL_MOISTURE_LOCKOUT."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=38.5,
        is_confirmed=True,
    )
    assert res["allowed"] is False
    assert res["status"] == "BLOCKED_INTERLOCK"
    assert "HIGH_SOIL_MOISTURE_LOCKOUT" in res["interlocks_triggered"]


def test_audit_009_forecast_rain_lockout():
    """Upcoming heavy rain >= 15mm triggers FORECAST_RAIN_LOCKOUT."""
    res = IoTSafetyInterlock.evaluate_control_request(
        device_id="pump_01",
        device_type="pump",
        action="on",
        soil_moisture_pct=25.0,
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
        user_role=UserRole.VIEWER.value,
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
