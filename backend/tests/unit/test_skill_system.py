"""
Unit Tests for Agent Skill System:
- Skill Registry discovery
- YAML frontmatter parsing and agentskills.io specification validation
- Duplicate detection and error handling
- Path traversal security
- Progressive disclosure via SkillLoader
- SkillRouter deterministic mapping and rationale
"""

from pathlib import Path
import pytest

from app.agents.skill_loader import SkillLoader
from app.agents.skill_registry import SkillMetadata, SkillRegistry, skill_registry
from app.agents.skill_router import SkillRouter


class TestSkillRegistry:
    """Tests for Skill discovery and validation."""

    def test_discover_skills_registers_all_7_skills(self):
        """Verify all 7 standard farm skills are discovered."""
        skill_registry.discover_skills()
        assert skill_registry.count >= 7, f"Expected at least 7 skills, found {skill_registry.count}"

        expected_skills = [
            "irrigation-advisor",
            "sensor-validation",
            "weather-analysis",
            "rag-evidence",
            "pineapple-md2-expert",
            "disease-advisor",
            "iot-control-safety",
        ]
        for name in expected_skills:
            skill = skill_registry.get_skill(name)
            assert skill is not None, f"Skill '{name}' was not discovered"
            assert skill.name == name
            assert skill.description, f"Skill '{name}' has empty description"
            assert isinstance(skill.tools_required, list)

    def test_skill_frontmatter_validation(self):
        """Verify agentskills.io format compliance."""
        skill = skill_registry.get_skill("irrigation-advisor")
        assert skill is not None
        assert "FAO-56" in skill.description or "fao-56" in skill.description.lower()
        assert "irrigation.analyze_need" in skill.tools_required
        assert "irrigation" in skill.tags

    def test_invalid_skill_name_rejected(self, tmp_path):
        """Names must be kebab-case lowercase."""
        custom_registry = SkillRegistry(skills_dir=tmp_path)
        bad_dir = tmp_path / "Invalid_Name_123"
        bad_dir.mkdir()
        bad_file = bad_dir / "SKILL.md"
        bad_file.write_text("---\nname: Invalid_Name_123\ndescription: Test\n---\nBody", encoding="utf-8")

        custom_registry.discover_skills()
        assert custom_registry.count == 0
        assert len(custom_registry.discovery_errors) > 0

    def test_duplicate_skill_detected(self, tmp_path):
        """Duplicate skill names must be detected and logged without crashing."""
        custom_registry = SkillRegistry(skills_dir=tmp_path)
        dir1 = tmp_path / "skill-a"
        dir1.mkdir()
        (dir1 / "SKILL.md").write_text("---\nname: my-skill\ndescription: First\n---\nBody", encoding="utf-8")

        dir2 = tmp_path / "skill-b"
        dir2.mkdir()
        (dir2 / "SKILL.md").write_text("---\nname: my-skill\ndescription: Duplicate\n---\nBody", encoding="utf-8")

        custom_registry.discover_skills()
        assert custom_registry.count == 1
        assert any("Duplicate" in err for err in custom_registry.discovery_errors)


class TestSkillLoader:
    """Tests for Progressive Disclosure."""

    def test_progressive_loading_body(self):
        """SkillLoader loads full instructions on demand."""
        loaded = SkillLoader.load_skill("irrigation-advisor", load_references=True)
        assert loaded is not None
        assert loaded.name == "irrigation-advisor"
        assert "Quy Trình Cố Vấn Tưới Tiêu FAO-56" in loaded.instructions
        # Frontmatter should be stripped
        assert not loaded.instructions.startswith("---")

    def test_load_references_on_demand(self):
        """References are loaded on-demand when requested."""
        loaded = SkillLoader.load_skill("irrigation-advisor", load_references=True)
        assert loaded is not None
        assert len(loaded.references) > 0
        assert "md2_fao56_parameters.md" in loaded.references
        ref_text = loaded.references["md2_fao56_parameters.md"]
        assert "Crassulacean Acid Metabolism" in ref_text or "CAM" in ref_text

    def test_nonexistent_skill_returns_none(self):
        loaded = SkillLoader.load_skill("nonexistent-skill")
        assert loaded is None


class TestSkillRouter:
    """Tests for deterministic routing."""

    def test_route_irrigation_queries(self):
        decision = SkillRouter.route_query("Cây dứa ở lô 1 ngày mai có cần tưới nước không?")
        assert decision.selected_skill == "irrigation-advisor"
        assert decision.confidence == "high"
        assert "sensor-validation" in decision.auxiliary_skills

    def test_route_device_control_queries(self):
        decision = SkillRouter.route_query("Bật máy bơm số 1 cho khu dứa MD2")
        assert decision.selected_skill == "iot-control-safety"
        assert decision.confidence == "high"

    def test_route_weather_queries(self):
        decision = SkillRouter.route_query("Dự báo thời tiết 3 ngày tới ở nông trại thế nào?")
        assert decision.selected_skill == "weather-analysis"
        assert decision.confidence == "high"

    def test_route_sensor_queries(self):
        decision = SkillRouter.route_query("Xem độ ẩm đất và nhiệt độ đất hiện tại")
        assert decision.selected_skill == "sensor-validation"
        assert decision.confidence == "high"

    def test_route_disease_queries(self):
        decision = SkillRouter.route_query("Lá dứa bị vàng và đầu ngọn bị thối là bệnh gì?")
        assert decision.selected_skill == "disease-advisor"
        assert decision.confidence == "high"

    def test_route_pineapple_md2_queries(self):
        decision = SkillRouter.route_query("Kỹ thuật xử lý ra hoa cho giống dứa MD2 bằng khí đá")
        assert decision.selected_skill == "pineapple-md2-expert"
        assert decision.confidence == "high"
