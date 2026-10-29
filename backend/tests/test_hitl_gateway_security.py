import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.action_confirmation import (
    create_pending_action,
    get_pending_action,
    validate_and_consume_action,
    update_action_status
)


class TestBackendHITLSecurity(unittest.TestCase):
    """Test suite for Backend-Enforced Human-in-the-Loop (HITL) Gateway."""

    def setUp(self):
        self.user_id = "user-1234"
        self.farm_id = "farm-5678"
        self.device_id = "pump-01"
        self.action = "on"
        self.payload = {
            "device_id": self.device_id,
            "action": self.action,
            "duration_minutes": 15
        }

    def test_normal_pending_action_and_consumption(self):
        """Scenario G: User creates pending action and validates consumption."""
        action_id = create_pending_action(
            tool_name="device.control",
            arguments=self.payload,
            user_id=self.user_id,
            farm_id=self.farm_id,
            ttl_minutes=5
        )
        self.assertIsNotNone(action_id)

        # Retrieve action
        action = get_pending_action(action_id)
        self.assertEqual(action.status, "PENDING")
        self.assertIsNotNone(action.param_hash)

        # Consume valid action
        ok, err, consumed = validate_and_consume_action(
            action_id=action_id,
            user_id=self.user_id,
            farm_id=self.farm_id,
            device_id=self.device_id,
            action=self.action
        )
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertEqual(consumed.status, "CONSUMED")

    def test_replay_attack_prevention(self):
        """Scenario M: Prevent replaying or reusing consumed approval token."""
        action_id = create_pending_action(
            tool_name="device.control",
            arguments=self.payload,
            user_id=self.user_id,
            farm_id=self.farm_id
        )

        # First consumption
        ok1, _, _ = validate_and_consume_action(action_id, self.user_id, self.farm_id, self.device_id, self.action)
        self.assertTrue(ok1)

        # Replay attempt (second consumption)
        ok2, err2, _ = validate_and_consume_action(action_id, self.user_id, self.farm_id, self.device_id, self.action)
        self.assertFalse(ok2)
        self.assertIn("Replay", err2)

    def test_cross_tenant_isolation(self):
        """Scenario L: User from farm A cannot consume action created for farm B."""
        action_id = create_pending_action(
            tool_name="device.control",
            arguments=self.payload,
            user_id=self.user_id,
            farm_id="farm-AAA"
        )

        # Attempt to consume from farm-BBB
        ok, err, _ = validate_and_consume_action(action_id, self.user_id, farm_id="farm-BBB", device_id=self.device_id, action=self.action)
        self.assertFalse(ok)
        self.assertIn("không thuộc về trang trại", err)

    def test_tampered_device_or_action_rejected(self):
        """Scenario K: Modifying device or action parameter fails verification."""
        action_id = create_pending_action(
            tool_name="device.control",
            arguments=self.payload,
            user_id=self.user_id,
            farm_id=self.farm_id
        )

        # Try to execute on different device (e.g. pump-99)
        ok, err, _ = validate_and_consume_action(action_id, self.user_id, self.farm_id, device_id="pump-99", action=self.action)
        self.assertFalse(ok)
        self.assertIn("không thể điều khiển", err)

        # Try to execute different action (e.g. off instead of on)
        ok2, err2, _ = validate_and_consume_action(action_id, self.user_id, self.farm_id, device_id=self.device_id, action="off")
        self.assertFalse(ok2)
        self.assertIn("không thể thực hiện", err2)


if __name__ == "__main__":
    unittest.main()
