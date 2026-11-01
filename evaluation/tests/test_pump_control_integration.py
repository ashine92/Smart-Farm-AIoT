"""
Evaluation and Integration Tests for Selective ThingsBoard Telemetry & Pump Control.
Verifies the zero-trust command pipeline:
- Identity & Role Authorization
- Farm and Device Multi-Station Resolution
- Two-step Human Confirmation
- Agronomic & Sensor Safety Interlocks
- Clear differentiation: requested vs acknowledged vs observed
"""

import sys
from pathlib import Path
backend_dir = Path(__file__).resolve().parents[2] / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import uuid
import pytest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace

from app.models.user import User, UserRole
from app.schemas.device import PumpControlRequest, PumpControlResponse
from app.services.device_command_service import DeviceCommandService
from app.core.action_confirmation import _pending_actions, _lock


def _run_sync(coro):
    """
    Lightweight coroutine runner that avoids Windows IOCP loopback socket
    allocation in restricted sandboxes.
    """
    stack = [coro]
    result = None
    exception = None
    while stack:
        current = stack[-1]
        try:
            if exception is not None:
                exc = exception
                exception = None
                step = current.throw(exc)
            else:
                step = current.send(result)
            result = None
            if hasattr(step, "__await__"):
                stack.append(step.__await__())
            elif hasattr(step, "send"):
                stack.append(step)
            else:
                result = step
        except StopIteration as e:
            stack.pop()
            result = e.value
        except Exception as e:
            stack.pop()
            exception = e
    if exception is not None:
        raise exception
    return result


@pytest.fixture(autouse=True)
def clean_pending_actions():
    with _lock:
        _pending_actions.clear()
    yield
    with _lock:
        _pending_actions.clear()


def test_pump_control_requires_authentication_and_permission():
    service = DeviceCommandService(db=None)

    # Inactive user
    inactive_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=False,
    )
    with pytest.raises(Exception) as exc_info:
        _run_sync(service.execute_pump_command(
            PumpControlRequest(enabled=True),
            current_user=inactive_user,
        ))
    assert "401" in str(exc_info.value) or "Xác thực" in str(exc_info.value)


def test_pump_control_two_step_confirmation_lifecycle():
    service = DeviceCommandService(db=None)
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    # Step 1: Turning pump ON without action_id returns pending_confirmation
    req_step1 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        soil_moisture_pct=25.0,
    )
    res_step1 = _run_sync(service.execute_pump_command(req_step1, current_user=admin_user))

    assert res_step1.status == "pending_confirmation"
    assert res_step1.execution_state == "pending_confirmation"
    assert res_step1.requested is True
    assert res_step1.acknowledged is False
    assert res_step1.observed is None
    assert res_step1.action_id is not None

    # Step 2: Confirming with the action_id dispatches to ThingsBoard (mocked)
    with patch("app.services.device_command_service.get_tb_token", return_value="mock_jwt_token"), \
         patch("httpx.AsyncClient") as mock_client:

        mock_inst = AsyncMock()
        mock_inst.post.return_value = SimpleNamespace(status_code=200, json=lambda: {"status": "SUCCESS"})
        mock_inst.__aenter__.return_value = mock_inst
        mock_inst.__aexit__.return_value = None
        mock_client.return_value = mock_inst

        req_step2 = PumpControlRequest(
            enabled=True,
            device_id="test-station-1",
            action_id=res_step1.action_id,
            soil_moisture_pct=25.0,
        )
        res_step2 = _run_sync(service.execute_pump_command(req_step2, current_user=admin_user))

        assert res_step2.status in ("transport_accepted", "acknowledged")
        assert res_step2.execution_state == "acknowledged"
        assert res_step2.requested is True
        assert res_step2.acknowledged is True
        assert res_step2.observed is None  # Observed state is confirmed when telemetry arrives
        assert res_step2.enabled is True


def test_pump_control_safety_interlock_blocks_over_irrigation():
    service = DeviceCommandService(db=None)
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    # Step 1: Request confirmation token
    req1 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        soil_moisture_pct=85.0,  # Extremely wet soil (> field capacity)
    )
    res1 = _run_sync(service.execute_pump_command(req1, current_user=admin_user))
    assert res1.action_id is not None

    # Step 2: Confirmation attempt with high soil moisture must be BLOCKED by safety interlock
    req2 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        action_id=res1.action_id,
        soil_moisture_pct=85.0,
        manual_override=False,
    )
    with pytest.raises(Exception) as exc_info:
        _run_sync(service.execute_pump_command(req2, current_user=admin_user))
    assert "409" in str(exc_info.value) or "interlock" in str(exc_info.value).lower() or "ẩm" in str(exc_info.value).lower()
