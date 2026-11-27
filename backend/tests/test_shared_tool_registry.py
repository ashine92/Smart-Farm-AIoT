import os
from pathlib import Path
import sys
import unittest

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.mcp.tools import register_all_tools
from app.mcp.core.tool_registry import tool_registry
from app.agents.skill_registry import skill_registry


class TestSharedToolRegistryReuse(unittest.TestCase):
    """Verify tool reuse across multiple skills and alias resolution."""

    @classmethod
    def setUpClass(cls):
        register_all_tools()
        skill_registry.discover_skills()

    def test_canonical_alias_resolution(self):
        """Test aliases resolve correctly to canonical tool."""
        self.assertEqual(tool_registry.resolve_name("kb.search"), "knowledge.search")
        self.assertEqual(tool_registry.resolve_name("iot.pump_start"), "device.control")
        self.assertEqual(tool_registry.resolve_name("iot.pump_stop"), "device.control")
        self.assertEqual(tool_registry.resolve_name("report.write"), "report.generate")

    def test_tools_reused_by_multiple_skills(self):
        """Principle A: Same tool instance referenced by multiple skills (S01-S07)."""
        s01 = skill_registry.get_skill("farm-research")
        s02 = skill_registry.get_skill("farm-data-acquisition")
        s03 = skill_registry.get_skill("farm-scientific-advisor")
        s04 = skill_registry.get_skill("pineapple-disease-diagnosis")
        s05 = skill_registry.get_skill("farm-report-automation")
        s06 = skill_registry.get_skill("farm-controlled-actions")
        s07 = skill_registry.get_skill("vietgap-traceability")

        for s in (s01, s02, s03, s04, s05, s06, s07):
            self.assertIsNotNone(s)

        # database.query_sensors shared between S02, S03 & S06
        self.assertIn("database.query_sensors", s02.tools_required)
        self.assertIn("database.query_sensors", s03.tools_required)
        self.assertIn("database.query_sensors", s06.tools_required)

        # weather.get_current & forecast.predict_environment shared between S02 & S03
        self.assertIn("weather.get_current", s02.tools_required)
        self.assertIn("weather.get_current", s03.tools_required)
        self.assertIn("forecast.predict_environment", s02.tools_required)
        self.assertIn("forecast.predict_environment", s03.tools_required)

        # knowledge.search shared between S01 & S04
        self.assertIn("knowledge.search", s01.tools_required)
        self.assertIn("knowledge.search", s04.tools_required)

        # table.query shared between S01, S03 & S04
        self.assertIn("table.query", s01.tools_required)
        self.assertIn("table.query", s03.tools_required)
        self.assertIn("table.query", s04.tools_required)

        # pump.get_history shared between S03 & S06
        self.assertIn("pump.get_history", s03.tools_required)
        self.assertIn("pump.get_history", s06.tools_required)

        # device.get_detail shared between S02 & S06
        self.assertIn("device.get_detail", s02.tools_required)
        self.assertIn("device.get_detail", s06.tools_required)

    def test_risk_level_governance(self):
        """Ensure risk levels are explicitly defined."""
        pump_tool = tool_registry.get_tool("device.control")
        self.assertEqual(pump_tool.risk_level.value, "L2")
        self.assertTrue(pump_tool.requires_confirmation)
        self.assertTrue(pump_tool.side_effect)

        kb_tool = tool_registry.get_tool("knowledge.search")
        self.assertEqual(kb_tool.risk_level.value, "L0")
        self.assertFalse(kb_tool.requires_confirmation)


if __name__ == "__main__":
    unittest.main()
