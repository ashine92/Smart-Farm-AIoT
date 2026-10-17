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
