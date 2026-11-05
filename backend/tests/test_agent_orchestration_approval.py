"""
Comprehensive Unit & Integration Test Suite for:
1. Agentic Tool Orchestration & Dynamic Tool Discovery
2. Human-in-the-Loop Approval Security & Anti-Replay
3. Parameter Hash Tampering Detection & Invariants
4. 4 Risk Levels (LOW, MEDIUM, HIGH, CRITICAL)
5. 8-Point Structured Explanation Framework
"""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import json
import uuid
import pytest

from app.core.action_confirmation import (
    ActionStatus,
    RiskLevel,
    PendingAction,
    classify_risk_level,
    generate_action_explanation,
    create_pending_action,
    get_pending_action,
    decline_pending_action,
    validate_and_consume_action,
    update_action_status,
)
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry


class TestRiskClassificationAndExplanation:
    """Verify Risk Level mapping and 8-point explanation generation."""

    def test_risk_levels(self):
        # High risk
        assert classify_risk_level("device.control", {"action": "on"}) == RiskLevel.HIGH.value
        assert classify_risk_level("iot.pump_start") == RiskLevel.HIGH.value
        assert classify_risk_level("notion-create-pages") == RiskLevel.HIGH.value
        assert classify_risk_level("create_file") == RiskLevel.HIGH.value

        # Critical risk
        assert classify_risk_level("system.bulk_delete_records") == RiskLevel.CRITICAL.value
        assert classify_risk_level("factory_reset_gateway") == RiskLevel.CRITICAL.value

        # Medium risk
        assert classify_risk_level("web.search") == RiskLevel.MEDIUM.value
        assert classify_risk_level("report_generate_draft") == RiskLevel.MEDIUM.value

        # Low risk
        assert classify_risk_level("weather.get_current") == RiskLevel.LOW.value
        assert classify_risk_level("database.query_sensors") == RiskLevel.LOW.value
        assert classify_risk_level("knowledge.search") == RiskLevel.LOW.value

    def test_explanation_8_points_device(self):
        args = {"device_id": "PUMP_MD2_01", "action": "on"}
        exp = generate_action_explanation("device.control", args, "HIGH", "Máy bơm P01")

        required_keys = [
            "why",
            "what",
            "params",
            "state_changes",
            "risk_if_approved",
            "consequences_if_declined",
            "reversibility",
            "alternatives",
        ]
        for k in required_keys:
            assert k in exp, f"Missing key in explanation: {k}"
            assert len(str(exp[k])) > 0

        assert "PUMP_MD2_01" in str(exp["params"]) or "PUMP_MD2_01" in str(exp["what"])
        assert "hoàn tác" in exp["reversibility"].lower()

    def test_explanation_8_points_external_mcp(self):
        # Notion
        exp_notion = generate_action_explanation("notion-create-pages", {"title": "Nhật ký"}, "HIGH")
        assert "Notion" in exp_notion["what"]
        assert "Lịch sử phiên bản" in exp_notion["reversibility"] or "Thùng rác" in exp_notion["reversibility"]

        # Google Drive
        exp_drive = generate_action_explanation("create_file", {"name": "report.docx"}, "HIGH")
        assert "Google Drive" in exp_drive["what"]
        assert "Version History" in exp_drive["reversibility"] or "Lịch sử" in exp_drive["reversibility"]


class TestApprovalSecurityAndAntiReplay:
    """Verify Zero-Trust Human Approval invariants."""

    def test_create_and_consume_happy_path(self):
        user_id = str(uuid.uuid4())
        farm_id = str(uuid.uuid4())
        args = {"device_id": "PUMP_TEST_01", "action": "on"}

        action_id = create_pending_action(
            tool_name="device.control",
            arguments=args,
            user_id=user_id,
            farm_id=farm_id,
            risk_level="HIGH",
            target="Máy bơm tưới 01",
        )

        pending = get_pending_action(action_id)
        assert pending is not None
        assert pending.status == "PENDING"
        assert pending.risk_level == "HIGH"

        # Valid single-use consumption
        ok, err, consumed = validate_and_consume_action(
            action_id=action_id,
            user_id=user_id,
            farm_id=farm_id,
            device_id="PUMP_TEST_01",
            action="on",
        )
        assert ok is True
        assert err is None
        assert consumed.status == "CONSUMED"
        assert consumed.consumed_by == user_id

        # Replay attack attempt: cannot consume second time
        ok2, err2, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_id,
            farm_id=farm_id,
            device_id="PUMP_TEST_01",
            action="on",
        )
        assert ok2 is False
        assert "đã được sử dụng" in err2 or "Replay" in err2

    def test_decline_action_strict_lockout(self):
        """Declined actions must be immutable and permanently blocked."""
        user_id = str(uuid.uuid4())
        farm_id = str(uuid.uuid4())
        args = {"device_id": "PUMP_LOCKOUT_01", "action": "on"}

        action_id = create_pending_action(
            tool_name="device.control",
            arguments=args,
            user_id=user_id,
            farm_id=farm_id,
        )

        # User declines with a specific reason
        reason_msg = "Thời tiết sắp mưa to 30mm, hủy lệnh bơm nước."
        success, msg = decline_pending_action(action_id, user_id=user_id, reason=reason_msg)
        assert success is True

        pending = get_pending_action(action_id)
        assert pending.status == "DECLINED"
        assert pending.decline_reason == reason_msg
        assert pending.declined_by == user_id

        # Attempt to consume after decline MUST FAIL
        ok, err, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_id,
            farm_id=farm_id,
            device_id="PUMP_LOCKOUT_01",
            action="on",
        )
        assert ok is False
        assert "TỪ CHỐI" in err
        assert reason_msg in err

    def test_parameter_tampering_detection(self):
        """Modifying parameters after action issuance triggers tamper detection."""
        user_id = str(uuid.uuid4())
        farm_id = str(uuid.uuid4())
        args = {"device_id": "VALVE_MD2_01", "action": "open", "flow_rate": 10}

        action_id = create_pending_action(
            tool_name="device.control",
            arguments=args,
            user_id=user_id,
            farm_id=farm_id,
        )

        pending = get_pending_action(action_id)
        # Maliciously mutate stored arguments directly
        pending.arguments["flow_rate"] = 1000

        ok, err, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_id,
            farm_id=farm_id,
            device_id="VALVE_MD2_01",
            action="open",
        )
        assert ok is False
        assert "giả mạo tham số" in err.lower() or "tampering" in err.lower()

    def test_expiration_lockout(self):
        """Expired actions (past 5 minutes) must be automatically rejected."""
        user_id = str(uuid.uuid4())
        farm_id = str(uuid.uuid4())
        args = {"device_id": "PUMP_EXPIRY_01", "action": "on"}

        action_id = create_pending_action(
            tool_name="device.control",
            arguments=args,
            user_id=user_id,
            farm_id=farm_id,
            ttl_minutes=0,  # Expires immediately
        )

        pending = get_pending_action(action_id)
        # Fast-forward created_at
        pending.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)

        ok, err, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_id,
            farm_id=farm_id,
            device_id="PUMP_EXPIRY_01",
            action="on",
        )
        assert ok is False
        assert "hết hạn" in err

    def test_scope_and_identity_binding(self):
        """Tokens bound to User A and Farm A cannot be used by User B or Farm B."""
        user_a = str(uuid.uuid4())
        user_b = str(uuid.uuid4())
        farm_a = str(uuid.uuid4())
        farm_b = str(uuid.uuid4())
        args = {"device_id": "PUMP_BINDING_01", "action": "on"}

        action_id = create_pending_action(
            tool_name="device.control",
            arguments=args,
            user_id=user_a,
            farm_id=farm_a,
        )

        # Cross-user execution attempt
        ok, err, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_b,
            farm_id=farm_a,
            device_id="PUMP_BINDING_01",
            action="on",
        )
        assert ok is False
        assert "không thuộc về người dùng" in err

        # Cross-farm execution attempt
        ok_farm, err_farm, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_a,
            farm_id=farm_b,
            device_id="PUMP_BINDING_01",
            action="on",
        )
        assert ok_farm is False
        assert "không thuộc về trang trại" in err_farm

        # Device mismatch
        ok_dev, err_dev, _ = validate_and_consume_action(
            action_id=action_id,
            user_id=user_a,
            farm_id=farm_a,
            device_id="DIFFERENT_PUMP_99",
            action="on",
        )
        assert ok_dev is False
        assert "không thể điều khiển thiết bị" in err_dev


@pytest.mark.asyncio
class TestToolRegistryConfirmationIntegration:
    """Verify tool_registry.confirm_and_execute behavior."""

    async def test_confirm_and_execute_rejection_flow(self):
        user_id = uuid.uuid4()
        action_id = create_pending_action(
            tool_name="device.control",
            arguments={"device_id": "PUMP_TEST_EXEC", "action": "on"},
            user_id=str(user_id),
            farm_id="farm-test-01",
        )

        ctx = ToolExecutionContext(
            user_id=user_id,
            user_role="ADMIN",
            permissions={"device.control"},
            active_farm_id=None,
            allowed_farm_ids=[],
            conversation_id="conv-01",
            request_id="req-01",
        )

        token = current_tool_context.set(ctx)
        try:
            # Reject via confirm_and_execute
            res_reject = await tool_registry.confirm_and_execute(
                action_id, "reject", reason="Độ ẩm đã đủ"
            )
            assert res_reject.isError is False

            # Verify that confirming subsequently fails
            res_confirm = await tool_registry.confirm_and_execute(action_id, "confirm")
            assert res_confirm.isError is True
            assert "DECLINED" in str(res_confirm.content) or "cannot be processed" in str(res_confirm.content)
        finally:
            current_tool_context.reset(token)

